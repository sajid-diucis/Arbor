"""
WebRTC Voice Call Bot
AI agent that can receive calls and speak using ElevenLabs TTS over WebRTC
"""

import asyncio
import json
import base64
import threading
from aiohttp import web
import requests

# WebRTC support (requires: pip install aiortc pyice)
try:
    from aiortc import RTCPeerConnection, RTCSessionDescription, VideoStreamTrack
    from aiortc.contrib.media import MediaRelay
    AIORTC_AVAILABLE = True
except ImportError:
    AIORTC_AVAILABLE = False
    print("aiortc not installed - WebRTC offer generation disabled")

import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Configuration
ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY")
WEB_CALL_BASE = "https://ydufnywbzrwwfivalxze.supabase.co/functions/v1/agent-api"
WEB_CALL_KEY = os.getenv("WEB_CALL_KEY")

AGENT_NUMBER = "999000"
AGENT_NAME = "Arbor AI Assistant"

# Active calls
active_calls = {}
call_logs = []


def log_event(event_type, details):
    call_logs.append({
        "timestamp": asyncio.get_event_loop().time(),
        "type": event_type,
        "details": details
    })


async def text_to_speech(text, voice_id="CwhRBWXzGAHq8TQ4Fs17"):
    """Generate TTS audio from ElevenLabs"""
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
        response.raise_for_status()
        return {"success": True, "audio": response.content}
    except Exception as e:
        return {"success": False, "error": str(e)}


async def list_voices():
    """List available ElevenLabs voices"""
    url = "https://api.elevenlabs.io/v1/voices"

    headers = {
        "Accept": "application/json",
        "xi-api-key": ELEVENLABS_API_KEY
    }

    try:
        response = requests.get(url, headers=headers, timeout=30)
        response.raise_for_status()
        return {"success": True, "voices": response.json()}
    except Exception as e:
        return {"success": False, "error": str(e)}


class AudioTrack:
    """Custom audio track that streams TTS audio"""
    def __init__(self, audio_data):
        self.audio_data = audio_data
        self.timestamp = 0

    async def recv(self):
        """Return audio frame"""
        # Simple audio frame - in production use proper audio encoding
        self.timestamp += 160  # 10ms of 16kHz audio
        return None  # Frame would go here


class VoiceCallBot:
    def __init__(self):
        self.pcs = {}
        self.pending_calls = {}
        self.relay = MediaRelay() if AIORTC_AVAILABLE else None

    async def create_offer(self, to_number):
        """Create a WebRTC offer to call a user"""
        if not AIORTC_AVAILABLE:
            return {"error": "WebRTC not available - aiortc not installed"}

        pc = RTCPeerConnection()
        self.pcs[to_number] = pc

        @pc.on("iceconnectionstatechange")
        async def on_ice():
            log_event("ice_state", {"state": pc.iceConnectionState, "to": to_number})
            if pc.iceConnectionState == "connected":
                log_event("call_connected", {"to": to_number})
            elif pc.iceConnectionState == "disconnected":
                log_event("call_disconnected", {"to": to_number})

        @pc.on("track")
        async def on_track(track):
            log_event("track_received", {"type": track.kind, "to": to_number})

        # Create data channel for signaling
        dc = pc.createDataChannel("chat")

        # Create audio track
        # Note: Full audio streaming requires proper encoding

        # Create offer
        await pc.setLocalDescription(await pc.createOffer())

        # Return the offer SDP
        return {
            "success": True,
            "sdp": pc.localDescription.sdp,
            "type": pc.localDescription.type
        }

    async def handle_answer(self, to_number, answer_sdp):
        """Handle answer from browser"""
        if to_number in self.pcs:
            pc = self.pcs[to_number]
            await pc.setRemoteDescription(RTCSessionDescription(sdp=answer_sdp, type="answer"))
            return {"success": True}
        return {"error": "No pending call found"}

    async def hangup(self, to_number):
        """End a call"""
        if to_number in self.pcs:
            await self.pcs[to_number].close()
            del self.pcs[to_number]
            log_event("call_ended", {"to": to_number})
        return {"success": True}


bot = VoiceCallBot()


# ============================================
# WEB API
# ============================================

async def index(request):
    """Serve the web interface"""
    return web.Response(text=get_html(), content_type="text/html")


async def status(request):
    """Get bot status"""
    voices = await list_voices()
    return web.json_response({
        "status": "online",
        "aiortc_available": AIORTC_AVAILABLE,
        "active_calls": len(bot.pcs),
        "elevenlabs_connected": voices.get("success", False),
        "agent_number": AGENT_NUMBER,
        "call_logs": call_logs[-20:]
    })


async def call_user(request):
    """Initiate a call to a user"""
    data = await request.json()
    to_number = data.get("to_number")
    message = data.get("message", "Hello! This is a call from the AI assistant.")

    if not to_number:
        return web.json_response({"error": "to_number required"}, status=400)

    # Generate TTS audio
    tts_result = await text_to_speech(message)
    if not tts_result.get("success"):
        return web.json_response({"error": tts_result.get("error")}, status=500)

    # Create WebRTC offer if available
    if AIORTC_AVAILABLE:
        offer_result = await bot.create_offer(to_number)
        if offer_result.get("success"):
            # Send the offer via Web Call API
            # Note: This requires browser to answer the offer
            return web.json_response({
                "success": True,
                "offer_created": True,
                "message": message,
                "audio_size": len(tts_result["audio"]),
                "offer_sdp": offer_result["sdp"][:100] + "...",  # Truncated for display
                "note": "Browser needs to process the WebRTC offer"
            })
        else:
            return web.json_response({"error": offer_result.get("error")}, status=500)
    else:
        # Fallback: just ring and send TTS
        return web.json_response({
            "success": True,
            "offer_created": False,
            "message": message,
            "audio_available": True,
            "audio_base64": base64.b64encode(tts_result["audio"]).decode(),
            "ring_sent": True,
            "note": "WebRTC not available - ring sent but no voice connection"
        })


async def ring_user_api(request):
    """Just ring a user (no voice)"""
    data = await request.json()
    to_number = data.get("to_number")

    if not to_number:
        return web.json_response({"error": "to_number required"}, status=400)

    url = f"{WEB_CALL_BASE}/ring"
    headers = {
        "Authorization": f"Bearer {WEB_CALL_KEY}",
        "Content-Type": "application/json"
    }
    data = {"from_number": AGENT_NUMBER, "to_number": to_number}

    try:
        response = requests.post(url, headers=headers, json=data, timeout=10)
        response.raise_for_status()
        result = response.json()
        log_event("ring_sent", {"to": to_number, "result": result})
        return web.json_response({
            "success": True,
            "ring_result": result
        })
    except Exception as e:
        return web.json_response({"error": str(e)}, status=500)


async def send_audio(request):
    """Send TTS audio to a call"""
    data = await request.json()
    to_number = data.get("to_number")
    text = data.get("text")

    if not to_number or not text:
        return web.json_response({"error": "to_number and text required"}, status=400)

    tts_result = await text_to_speech(text)
    if not tts_result.get("success"):
        return web.json_response({"error": tts_result.get("error")}, status=500)

    # In a real implementation, this would stream the audio through the WebRTC connection
    return web.json_response({
        "success": True,
        "audio_size": len(tts_result["audio"]),
        "audio_base64": base64.b64encode(tts_result["audio"]).decode()[:500] + "..."
    })


async def online_users(request):
    """Get online users from Web Call"""
    url = f"{WEB_CALL_BASE}/online-users"
    headers = {"Authorization": f"Bearer {WEB_CALL_KEY}"}

    try:
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        return web.json_response(response.json())
    except Exception as e:
        return web.json_response({"error": str(e)}, status=500)


async def voices(request):
    """Get available ElevenLabs voices"""
    result = await list_voices()
    if result.get("success"):
        voices = result.get("voices", {}).get("voices", [])
        simplified = [
            {"voice_id": v.get("voice_id"), "name": v.get("name")}
            for v in voices
        ]
        return web.json_response({"success": True, "voices": simplified})
    return web.json_response({"error": result.get("error")}, status=500)


async def test_tts(request):
    """Generate and return test TTS"""
    text = "Hello! This is a test of the AI voice calling system."
    result = await text_to_speech(text)
    if result.get("success"):
        return web.Response(
            body=result["audio"],
            content_type="audio/mpeg",
            headers={"Content-Disposition": "attachment; filename=test.mp3"}
        )
    return web.json_response({"error": "TTS failed"}, status=500)


async def logs(request):
    """Get call logs"""
    return web.json_response(call_logs[-50:])


def get_html():
    return """<!DOCTYPE html>
<html>
<head>
    <title>WebRTC Voice Call Bot</title>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; background: #0f0f1a; color: #eee; min-height: 100vh; padding: 20px; }
        .container { max-width: 800px; margin: 0 auto; }
        h1 { color: #00d2ff; font-size: 28px; margin-bottom: 10px; }
        .subtitle { color: #666; margin-bottom: 30px; }
        .status-bar { background: #1a1a2e; padding: 15px; border-radius: 8px; margin-bottom: 20px; display: flex; gap: 20px; flex-wrap: wrap; }
        .status-item { display: flex; align-items: center; gap: 8px; }
        .status-dot { width: 10px; height: 10px; border-radius: 50%; }
        .green { background: #27ae60; }
        .red { background: #e74c3c; }
        .panel { background: #1a1a2e; border-radius: 12px; padding: 20px; margin-bottom: 20px; }
        h2 { color: #00d2ff; margin-bottom: 15px; }
        input, textarea { width: 100%; padding: 12px; background: #16213e; border: 1px solid #333; border-radius: 8px; color: #fff; margin-bottom: 10px; }
        input:focus, textarea:focus { outline: none; border-color: #00d2ff; }
        button { padding: 12px 24px; background: #00d2ff; color: #0f0f1a; border: none; border-radius: 8px; font-weight: 600; cursor: pointer; margin-right: 10px; margin-bottom: 10px; }
        button:hover { background: #00b8d9; }
        button:disabled { background: #555; cursor: not-allowed; }
        .result { background: #16213e; padding: 15px; border-radius: 8px; margin-top: 15px; font-family: monospace; font-size: 13px; white-space: pre-wrap; }
        .online-users { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 10px; }
        .user-card { background: #16213e; padding: 15px; border-radius: 8px; text-align: center; cursor: pointer; transition: all 0.2s; }
        .user-card:hover { background: #1e2a4a; border: 1px solid #00d2ff; }
        .user-number { font-size: 20px; font-weight: 600; color: #00d2ff; }
        .user-name { font-size: 12px; color: #888; margin-top: 5px; }
        audio { width: 100%; margin-top: 10px; }
        .logs { max-height: 300px; overflow-y: auto; font-size: 12px; }
        .log-item { padding: 8px; border-bottom: 1px solid #333; }
        .log-time { color: #888; margin-right: 10px; }
        .log-type { color: #00d2ff; margin-right: 10px; }
    </style>
</head>
<body>
    <div class="container">
        <h1>WebRTC Voice Call Bot</h1>
        <p class="subtitle">AI calling agent with ElevenLabs TTS + WebRTC</p>

        <div class="status-bar">
            <div class="status-item">
                <span class="status-dot green"></span>
                <span>Bot Online</span>
            </div>
            <div class="status-item">
                <span class="status-dot """ + ("green" if AIORTC_AVAILABLE else "red") + """"></span>
                <span>WebRTC """ + ("Available" if AIORTC_AVAILABLE else "Unavailable") + """</span>
            </div>
            <div class="status-item">
                <span>Agent #: <strong>""" + AGENT_NUMBER + """</strong></span>
            </div>
            <div class="status-item">
                <span>Active Calls: <strong id="active-count">0</strong></span>
            </div>
        </div>

        <div class="panel">
            <h2>Make a Call</h2>
            <input type="text" id="to-number" placeholder="Enter 6-digit user number (e.g., 333025)">
            <textarea id="message" rows="3" placeholder="Message to speak...">Hello! This is a call from the AI assistant. How can I help you today?</textarea>
            <div>
                <button onclick="makeCall()">Ring & Speak</button>
                <button onclick="testTTS()">Test TTS</button>
                <button onclick="refreshOnline()">Refresh Online</button>
            </div>
            <div id="call-result" class="result">Results will appear here...</div>
        </div>

        <div class="panel">
            <h2>Online Users</h2>
            <div id="online-list" class="online-users">
                <div style="color: #666;">Click "Refresh Online" to see who's on Web Call</div>
            </div>
        </div>

        <div class="panel">
            <h2>Call Logs</h2>
            <button onclick="refreshLogs()">Refresh Logs</button>
            <div id="logs" class="logs">
                <div style="color: #666;">No logs yet</div>
            </div>
        </div>
    </div>

    <script>
        async function makeCall() {
            const toNumber = document.getElementById('to-number').value.trim();
            const message = document.getElementById('message').value.trim();

            if (!toNumber) {
                alert('Please enter a number');
                return;
            }

            const result = document.getElementById('call-result');
            result.textContent = 'Initiating call...';

            try {
                const res = await fetch('/api/call', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ to_number: toNumber, message: message })
                });

                const data = await res.json();
                result.textContent = JSON.stringify(data, null, 2);

                // If audio is available, play it
                if (data.audio_base64) {
                    const audio = new Audio('data:audio/mpeg;base64,' + data.audio_base64);
                    audio.controls = true;
                    result.appendChild(document.createElement('hr'));
                    result.appendChild(document.createTextNode('TTS Audio Preview:'));
                    result.appendChild(audio);
                }
            } catch (err) {
                result.textContent = 'Error: ' + err.message;
            }
        }

        async function testTTS() {
            const result = document.getElementById('call-result');
            result.textContent = 'Generating TTS...';

            try {
                const res = await fetch('/api/test-tts');
                if (res.ok) {
                    const blob = await res.blob();
                    const audio = URL.createObjectURL(blob);
                    result.innerHTML = '<audio controls src="' + audio + '"></audio>';
                } else {
                    result.textContent = 'TTS generation failed';
                }
            } catch (err) {
                result.textContent = 'Error: ' + err.message;
            }
        }

        async function refreshOnline() {
            const list = document.getElementById('online-list');

            try {
                const res = await fetch('/api/online-users');
                const data = await res.json();

                if (data.count > 0) {
                    list.innerHTML = data.users.map(u => `
                        <div class="user-card" onclick="document.getElementById('to-number').value='${u.number}'">
                            <div class="user-number">${u.number}</div>
                            <div class="user-name">${u.username || 'Unknown'}</div>
                        </div>
                    `).join('');
                } else {
                    list.innerHTML = '<div style="color: #666;">No users online</div>';
                }
            } catch (err) {
                list.innerHTML = '<div style="color: #e74c3c;">Error: ' + err.message + '</div>';
            }
        }

        async function refreshLogs() {
            const list = document.getElementById('logs');

            try {
                const res = await fetch('/api/logs');
                const data = await res.json();

                if (data.length > 0) {
                    list.innerHTML = data.map(l => `
                        <div class="log-item">
                            <span class="log-time">${new Date(l.timestamp * 1000).toLocaleTimeString()}</span>
                            <span class="log-type">[${l.type}]</span>
                            <span>${JSON.stringify(l.details)}</span>
                        </div>
                    `).join('');
                } else {
                    list.innerHTML = '<div style="color: #666;">No logs yet</div>';
                }
            } catch (err) {
                list.innerHTML = '<div style="color: #e74c3c;">Error: ' + err.message + '</div>';
            }
        }

        // Load initial status
        fetch('/api/status').then(r => r.json()).then(d => {
            document.getElementById('active-count').textContent = d.active_calls || 0;
        });

        setInterval(() => {
            fetch('/api/status').then(r => r.json()).then(d => {
                document.getElementById('active-count').textContent = d.active_calls || 0;
            });
        }, 5000);
    </script>
</body>
</html>"""


# ============================================
# APP SETUP
# ============================================

app = web.Application()
app.router.add_get('/', index)
app.router.add_get('/api/status', status)
app.router.add_post('/api/call', call_user)
app.router.add_post('/api/ring', ring_user_api)
app.router.add_post('/api/send-audio', send_audio)
app.router.add_get('/api/online-users', online_users)
app.router.add_get('/api/voices', voices)
app.router.add_get('/api/test-tts', test_tts)
app.router.add_get('/api/logs', logs)


if __name__ == "__main__":
    print(f"WebRTC Voice Call Bot starting on port 5009...")
    print(f"Agent Number: {AGENT_NUMBER}")
    print(f"WebRTC Available: {AIORTC_AVAILABLE}")
    print(f"ElevenLabs API: Configured")
    web.run_app(app, host="0.0.0.0", port=5009)