"""
Voice Agent - Full Streaming Pipeline
Stream TTS directly to WebRTC with minimal latency

Architecture:
- Streaming Claude (sentence by sentence)
- ElevenLabs streaming PCM
- asyncio Queue bridging TTS to WebRTC
- WebRTC audio track running on 20ms clock
- STT via accumulated buffer (shortcut)
"""

import asyncio
import json
import time
import re
import struct
import requests
from datetime import datetime
from typing import Optional, Dict, Any
from aiortc import RTCPeerConnection, RTCSessionDescription, RTCIceCandidate, AudioStreamTrack, RTCConfiguration, RTCIceServer
import aiohttp

import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# ============================================
# CONFIGURATION
# ============================================

ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
OPENROUTER_MODEL = "anthropic/claude-3-haiku"

WEB_CALL_BASE = "https://ydufnywbzrwwfivalxze.supabase.co/functions/v1/agent-api"
WEB_CALL_KEY = os.getenv("WEB_CALL_KEY")

AGENT_NUMBER = "999000"
AGENT_NAME = "Arbor AI Assistant"

# WebRTC config - MUST include TURN for NAT traversal
ICESERVERS = [
    RTCIceServer('stun:stun.l.google.com:19302'),
    RTCIceServer('stun:stun1.l.google.com:19302'),
    # TURN server - same as browser for relay path
    RTCIceServer('turn:openrelay.metered.ca:80', credential='openrelay', username='openrelay'),
]

# Audio config - 48kHz, 20ms frames = 960 samples per frame
SAMPLE_RATE = 48000
FRAME_DURATION_MS = 20
SAMPLES_PER_FRAME = SAMPLE_RATE * FRAME_DURATION_MS // 1000  # 960 samples
BYTES_PER_SAMPLE = 2  # 16-bit PCM
FRAME_SIZE_BYTES = SAMPLES_PER_FRAME * BYTES_PER_SAMPLE  # 1920 bytes

# ============================================
# AUDIO QUEUE - Bridge between TTS and WebRTC
# ============================================

class AudioQueue:
    """FIFO queue for PCM audio chunks with silence fill"""
    def __init__(self, maxsize=100):
        self.queue = asyncio.Queue(maxsize=maxsize)
        self.sent_silence = 0

    async def put(self, chunk: bytes):
        """Add PCM chunk from ElevenLabs"""
        try:
            self.queue.put_nowait(chunk)
        except asyncio.QueueFull:
            pass  # Drop if full, will fill with silence

    async def get(self) -> bytes:
        """Get PCM frame for WebRTC - returns silence if empty"""
        try:
            chunk = self.queue.get_nowait()
            self.sent_silence = 0
            return chunk
        except asyncio.QueueEmpty:
            self.sent_silence += 1
            # Return silence frame (silent PCM = zeros)
            return b'\x00' * FRAME_SIZE_BYTES

    def is_empty(self) -> bool:
        return self.queue.empty()

    def clear(self):
        """Clear queue"""
        while not self.queue.empty():
            try:
                self.queue.get_nowait()
            except asyncio.QueueEmpty:
                break


# ============================================
# WEBRTC AUDIO TRACK - Pulls from queue on 20ms clock
# ============================================

class AudioTrack(AudioStreamTrack):
    """WebRTC audio track that pulls PCM from queue every 20ms"""

    def __init__(self, audio_queue: AudioQueue):
        super().__init__()
        self.audio_queue = audio_queue
        self._started = False

    async def start(self):
        self._started = True

    async def stop(self):
        self._started = False
        await super().stop()

    async def recv(self):
        """Called by WebRTC every ~20ms - must return a frame"""
        if not self._started:
            return None

        # Pull from queue (or get silence)
        frame_data = await self.audio_queue.get()

        # Pad or trim to exact frame size
        if len(frame_data) < FRAME_SIZE_BYTES:
            frame_data = frame_data + b'\x00' * (FRAME_SIZE_BYTES - len(frame_data))
        elif len(frame_data) > FRAME_SIZE_BYTES:
            frame_data = frame_data[:FRAME_SIZE_BYTES]

        # Return the raw PCM data
        # AudioStreamTrack expects raw PCM in bytes
        return frame_data


# ============================================
# VOICE AGENT - Main class
# ============================================

class VoiceAgent:
    def __init__(self):
        self.peer_connections: Dict[str, Dict] = {}
        self.conversations: Dict[str, list] = {}
        self.running = True
        self.audio_queues: Dict[str, AudioQueue] = {}

    # ==========================================
    # API HELPERS
    # ==========================================

    def api_headers(self):
        return {
            "Authorization": f"Bearer {WEB_CALL_KEY}",
            "Content-Type": "application/json"
        }

    async def register_presence(self):
        try:
            response = requests.post(
                f"{WEB_CALL_BASE}/presence",
                headers=self.api_headers(),
                json={"username": AGENT_NAME},
                timeout=10
            )
            return response.status_code == 200
        except:
            return False

    async def get_online_users(self) -> list:
        try:
            response = requests.get(f"{WEB_CALL_BASE}/online-users", headers=self.api_headers(), timeout=10)
            if response.status_code == 200:
                return response.json().get("users", [])
        except:
            pass
        return []

    async def dial(self, to_number: str, sdp_offer: str) -> bool:
        try:
            response = requests.post(
                f"{WEB_CALL_BASE}/dial",
                headers=self.api_headers(),
                json={"to_number": to_number, "sdp": {"type": "offer", "sdp": sdp_offer}},
                timeout=10
            )
            return response.json().get("ok", False)
        except Exception as e:
            print(f"Dial error: {e}")
            return False

    async def send_ice(self, to_number: str, candidate: dict) -> bool:
        try:
            response = requests.post(
                f"{WEB_CALL_BASE}/ice",
                headers=self.api_headers(),
                json={"to_number": to_number, "candidate": candidate},
                timeout=10
            )
            return response.status_code == 200
        except:
            return False

    async def hangup(self, to_number: str) -> bool:
        try:
            response = requests.post(
                f"{WEB_CALL_BASE}/hangup",
                headers=self.api_headers(),
                json={"to_number": to_number},
                timeout=10
            )
            return response.status_code == 200
        except:
            return False

    async def get_signals(self) -> list:
        try:
            response = requests.get(f"{WEB_CALL_BASE}/signals", headers=self.api_headers(), timeout=5)
            if response.status_code == 200:
                return response.json().get("signals", [])
        except:
            pass
        return []

    # ==========================================
    # ELEVENLABS STREAMING TTS → PCM
    # ==========================================

    async def stream_tts_to_queue(self, text: str, queue: AudioQueue, voice_id: str = "CwhRBWXzGAHq8TQ4Fs17"):
        """Stream TTS from ElevenLabs directly into queue as PCM chunks"""
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/stream"

        headers = {
            "Accept": "audio/pcm",  # Raw PCM, not MP3
            "Content-Type": "application/json",
            "xi-api-key": ELEVENLABS_API_KEY
        }

        data = {
            "text": text,
            "voice_settings": {
                "stability": 0.5,
                "similarity_boost": 0.75
            },
            "output_format": "pcm_48000",  # Raw PCM at 48kHz
            "model_id": "eleven_turbo_v2_5"
        }

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(url, headers=headers, json=data, timeout=aiohttp.ClientTimeout(total=60)) as resp:
                    if resp.status == 200:
                        async for chunk in resp.content.iter_chunked(4096):
                            if chunk:
                                await queue.put(chunk)
                                # Don't wait - keep streaming
        except Exception as e:
            print(f"TTS stream error: {e}")

    async def generate_tts(self, text: str, voice_id: str = "CwhRBWXzGAHq8TQ4Fs17") -> bytes:
        """Generate full TTS audio (non-streaming fallback)"""
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"

        headers = {
            "Accept": "audio/mpeg",
            "Content-Type": "application/json",
            "xi-api-key": ELEVENLABS_API_KEY
        }

        data = {
            "text": text,
            "voice_settings": {
                "stability": 0.5,
                "similarity_boost": 0.75
            }
        }

        try:
            response = requests.post(url, headers=headers, json=data, timeout=30)
            if response.status_code == 200:
                return response.content
        except Exception as e:
            print(f"TTS error: {e}")
        return b""

    # ==========================================
    # STREAMING CLAUDE - Sentence by sentence
    # ==========================================

    async def stream_claude_sentences(self, user_message: str, phone_number: str, sentence_callback):
        """Stream Claude response, yield sentences as they complete"""
        if phone_number not in self.conversations:
            self.conversations[phone_number] = []

        history = self.conversations[phone_number][-10:]

        system_prompt = f"""You are {AGENT_NAME}, an AI voice assistant on a phone call.
Rules:
- Keep responses very concise (1-2 sentences)
- Be friendly and helpful
- Speak naturally as if on a phone call
- If user says goodbye, say goodbye
"""

        messages = [{"role": "system", "content": system_prompt}]
        for msg in history:
            messages.append({"role": msg["role"], "content": msg["content"]})
        messages.append({"role": "user", "content": user_message})

        try:
            # Use streaming endpoint
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    "https://openrouter.ai/api/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                        "Content-Type": "application/json",
                        "HTTP-Referer": "http://localhost:5009",
                        "X-Title": "Voice Agent"
                    },
                    json={
                        "model": OPENROUTER_MODEL,
                        "messages": messages,
                        "max_tokens": 512
                    },
                    timeout=aiohttp.ClientTimeout(total=60)
                ) as resp:
                    if resp.status == 200:
                        full_response = ""
                        buffer = ""

                        async for line in resp.content:
                            if line:
                                try:
                                    text = line.decode('utf-8').strip()
                                    if text.startswith('data: '):
                                        data_str = text[6:]
                                        if data_str == '[DONE]':
                                            break
                                        data = json.loads(data_str)
                                        if 'choices' in data and len(data['choices']) > 0:
                                            delta = data['choices'][0].get('delta', {})
                                            if 'content' in delta:
                                                token = delta['content']
                                                full_response += token
                                                buffer += token

                                                # Check for sentence end
                                                if re.search(r'[.!?]\s', buffer):
                                                    sentences = re.split(r'[.!?]\s+', buffer)
                                                    for sent in sentences[:-1]:
                                                        if sent.strip():
                                                            sentence_callback(sent.strip() + '.')
                                                    buffer = sentences[-1] if sentences else ""
                                except:
                                    pass

                        # Send remaining buffer
                        if buffer.strip():
                            sentence_callback(buffer.strip())

                        # Add to history
                        self.conversations[phone_number].append({"role": "user", "content": user_message})
                        self.conversations[phone_number].append({"role": "assistant", "content": full_response})

                        return full_response

        except Exception as e:
            print(f"Claude streaming error: {e}")

        return "I'm sorry, I had trouble with that."

    # ==========================================
    # SIMPLIFIED: Non-streaming Claude with TTS
    # ==========================================

    async def say_text(self, text: str, to_number: str):
        """Speak text to user via TTS queue"""
        if to_number not in self.audio_queues:
            self.audio_queues[to_number] = AudioQueue()
            self.audio_queues[to_number].clear()

        # Stream TTS directly to queue
        await self.stream_tts_to_queue(text, self.audio_queues[to_number])

    async def say_and_wait(self, text: str, to_number: str, duration: float = 3.0):
        """Speak text and wait for duration (for demo)"""
        await self.say_text(text, to_number)
        await asyncio.sleep(duration)

    # ==========================================
    # SEND LOCAL ICE CANDIDATES
    # ==========================================

    async def send_local_ice_candidates(self, to_number: str, pc: RTCPeerConnection):
        """Parse SDP and send local ICE candidates to browser"""
        try:
            local_desc = pc.localDescription
            if not local_desc or not local_desc.sdp:
                return

            lines = local_desc.sdp.split('\r\n')
            mline_index = 0

            for line in lines:
                if line.startswith('m='):
                    mline_index += 1
                elif line.startswith('a=candidate:'):
                    parts = line[12:].split()
                    if len(parts) >= 8:
                        cand_str = f"{parts[0]} {parts[1]} {parts[2]} {parts[3]} {parts[4]} {parts[5]} typ {parts[7]}"
                        if len(parts) > 8 and parts[8] == 'raddr':
                            cand_str += f" raddr {parts[9]}"
                        if len(parts) > 10 and parts[10] == 'rport':
                            cand_str += f" rport {parts[11]}"

                        await self.send_ice(to_number, {
                            "candidate": cand_str,
                            "sdpMid": None,
                            "sdpMLineIndex": mline_index - 1 if mline_index > 0 else 0
                        })
                        print(f"ICE: sent candidate")

        except Exception as e:
            print(f"send_local_ice_candidates error: {e}")

    # ==========================================
    # WEBRTC CALL SETUP
    # ==========================================

    async def create_peer_connection(self, to_number: str):
        """Create WebRTC peer connection with TURN support"""
        from aiortc import RTCConfiguration

        config = RTCConfiguration(ICESERVERS)
        pc = RTCPeerConnection(config)

        @pc.on("iceconnectionstatechange")
        async def on_ice():
            print(f"ICE state for {to_number}: {pc.iceConnectionState}")
            if pc.iceConnectionState == "connected":
                self.peer_connections[to_number]["connected"] = True
                print(f"✅ Connected to {to_number}")
            elif pc.iceConnectionState == "failed":
                self.peer_connections[to_number]["connected"] = False
                print(f"❌ ICE failed for {to_number}")

        @pc.on("track")
        async def on_track(event):
            print(f"📞 Received track: {event.track.kind}")
            if event.track.kind == "audio":
                # Handle incoming audio from user
                self._handle_incoming_audio(to_number, event.track)

        # Create audio queue for this call
        self.audio_queues[to_number] = AudioQueue()

        # Create audio track for outbound
        audio_track = AudioTrack(self.audio_queues[to_number])
        pc.addTrack(audio_track)

        self.peer_connections[to_number] = {
            "pc": pc,
            "connected": False,
            "audio_track": audio_track
        }

        return pc

    def _handle_incoming_audio(self, to_number: str, track):
        """Handle incoming audio from user (placeholder for STT)"""
        print(f"User audio track received from {to_number}")

    async def call_user(self, to_number: str, initial_message: str = None):
        """Make a call with full streaming pipeline"""
        if initial_message is None:
            initial_message = "Hello! This is a call from the AI assistant. How can I help you today?"

        print(f"Calling {to_number}...")

        # Create peer connection
        pc = await self.create_peer_connection(to_number)

        # Create offer
        offer = await pc.createOffer()
        await pc.setLocalDescription(offer)

        print(f"Created offer SDP (length: {len(pc.localDescription.sdp)})")

        # Wait for ICE gathering to complete
        while pc.iceGatheringState != "complete":
            await asyncio.sleep(0.1)

        print(f"ICE gathering complete, sending candidates...")
        await self.send_local_ice_candidates(to_number, pc)

        # Dial
        success = await self.dial(to_number, pc.localDescription.sdp)
        if not success:
            print("Dial failed")
            return False

        print(f"Offer sent to {to_number} - Browser should show incoming call!")
        print("Waiting for answer (accept the call on browser)...")

        # Poll for answer - start fast (every 100ms for first 2 seconds)
        start_time = time.time()
        poll_count = 0

        while time.time() - start_time < 30:
            # Fast polling first 2 seconds
            delay = 0.1 if poll_count < 20 else 0.5
            await asyncio.sleep(delay)
            poll_count += 1

            signals = await self.get_signals()

            if signals:
                print(f"Got {len(signals)} signals")

            for signal in signals:
                if not isinstance(signal, dict):
                    print(f"Non-dict signal: {signal}")
                    continue

                signal_type = signal.get("type")
                from_num = signal.get("from_number")
                signal_id = signal.get("id")

                print(f"Signal: type={signal_type}, from={from_num}, id={signal_id}")
                print(f"  full signal: {signal}")

                if from_num != to_number:
                    print(f"  -> Not for us (we're calling {to_number})")
                    continue

                if signal_type == "answer":
                    sdp_data = signal.get("data", {})
                    print(f"=== ANSWER RECEIVED! ===")
                    print(f"SDP length: {len(sdp_data.get('sdp', ''))}")
                    await pc.setRemoteDescription(
                        RTCSessionDescription(sdp=sdp_data.get("sdp", ""), type="answer")
                    )
                    print(f"Remote description set!")
                    return True

                elif signal_type == "ice":
                    print(f"ICE candidate from browser")
                    ice_data = signal.get("data", {})
                    if ice_data.get("candidate"):
                        try:
                            cand = RTCIceCandidate(
                                sdp_mid=ice_data.get("sdpMid"),
                                sdp_mline_index=ice_data.get("sdpMLineIndex"),
                                candidate=ice_data.get("candidate")
                            )
                            await pc.addIceCandidate(cand)
                            print(f"Added ICE candidate")
                        except Exception as e:
                            print(f"ICE add error: {e}")

                elif signal_type == "hangup":
                    print(f"User hung up")
                    return False

        print(f"Timeout waiting for answer")
        return False

    # ==========================================
    # PRESENCE LOOP
    # ==========================================

    async def presence_loop(self):
        while self.running:
            await self.register_presence()
            await asyncio.sleep(15)


# ============================================
# TEST FUNCTIONS
# ============================================

async def test_services():
    """Test all services"""
    agent = VoiceAgent()

    print("=" * 50)
    print("VOICE AGENT - Full Streaming Pipeline Test")
    print("=" * 50)

    # Test presence
    print("\n[1] Register presence...")
    result = await agent.register_presence()
    print(f"    {'OK' if result else 'FAIL'} Presence")

    # Test online users
    print("\n[2] Online users:")
    users = await agent.get_online_users()
    for u in users:
        print(f"    - {u.get('number')} ({u.get('username', 'unknown')})")

    # Test TTS (generate)
    print("\n[3] ElevenLabs TTS (non-streaming)...")
    audio = await agent.generate_tts("Hello! This is a test of the voice agent.")
    print(f"    {'OK' if audio else 'FAIL'} Generated {len(audio)} bytes")

    # Test streaming TTS to queue
    print("\n[4] ElevenLabs TTS (streaming to queue)...")
    queue = AudioQueue()
    await agent.stream_tts_to_queue("Testing streaming TTS.", queue)
    await asyncio.sleep(2)  # Wait for stream
    chunks = 0
    while not queue.is_empty():
        try:
            chunk = queue.get_nowait()
            chunks += 1
        except:
            break
    print(f"    {'OK' if chunks > 0 else 'FAIL'} Got {chunks} chunks from queue")

    print("\n" + "=" * 50)
    print("Tests complete")
    print("=" * 50)

    return agent


async def call_number(to_number: str, message: str = None):
    """Call a number with full streaming"""
    agent = VoiceAgent()
    await agent.register_presence()

    success = await agent.call_user(to_number, message)

    if success:
        print(f"Call to {to_number} connected! Streaming audio...")
        # Keep running for 30 seconds to let audio stream
        await asyncio.sleep(30)
    else:
        print(f"Call to {to_number} failed")

    return success


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:
        number = sys.argv[1]
        message = sys.argv[2] if len(sys.argv) > 2 else None
        asyncio.run(call_number(number, message))
    else:
        asyncio.run(test_services())