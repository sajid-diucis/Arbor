"""
Voice Call Agent - AI Agent that calls users via Web Call
Uses: OpenRouter (Claude) + ElevenLabs (TTS) + Web Call API
"""

import os
import json
import base64
import requests
from datetime import datetime
from flask import Flask, jsonify, request, render_template, send_file
from io import BytesIO

import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

app = Flask(__name__)

# ============================================
# CONFIGURATION
# ============================================

# OpenRouter (Claude API)
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
OPENROUTER_API_URL = "https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_MODEL = "anthropic/claude-3-haiku"

# ElevenLabs
ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY")

# Web Call API (Lovable)
WEB_CALL_BASE = "https://ydufnywbzrwwfivalxze.supabase.co/functions/v1/agent-api"
WEB_CALL_KEY = os.getenv("WEB_CALL_KEY")

# Agent configuration
AGENT_NUMBER = "999000"  # The agent's caller ID
AGENT_NAME = "Arbor AI Assistant"

# ============================================
# CONVERSATION MEMORY
# ============================================
conversations = {}  # {phone_number: [{"role": "user"/"assistant", "content": "...}]}
call_history = []   # List of all calls made

# ============================================
# UTILITY FUNCTIONS
# ============================================

def log_call(action, from_num, to_num, details=""):
    """Log call activity"""
    call_history.append({
        "timestamp": datetime.now().isoformat(),
        "action": action,
        "from": from_num,
        "to": to_num,
        "details": details
    })
    if len(call_history) > 100:
        call_history.pop(0)

def call_openrouter(prompt, system_prompt="", max_tokens=1024):
    """Call Claude via OpenRouter"""
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": "http://localhost:5008",
        "X-Title": "Voice Call Agent"
    }

    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})

    data = {
        "model": OPENROUTER_MODEL,
        "messages": messages,
        "max_tokens": max_tokens
    }

    try:
        response = requests.post(OPENROUTER_API_URL, headers=headers, json=data, timeout=60)
        response.raise_for_status()
        result = response.json()

        if "choices" in result and len(result["choices"]) > 0:
            return {
                "success": True,
                "response": result["choices"][0]["message"]["content"],
                "model": result.get("model", "unknown")
            }
        else:
            return {"success": False, "error": "No response from API"}
    except requests.exceptions.RequestException as e:
        return {"success": False, "error": str(e)}

def text_to_speech(text, voice_id="CwhRBWXzGAHq8TQ4Fs17"):
    """
    Convert text to speech using ElevenLabs
    Default voice: Rachel (friendly, conversational)
    """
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
        return {"success": True, "audio": response.content, "content_type": "audio/mpeg"}
    except requests.exceptions.RequestException as e:
        return {"success": False, "error": str(e)}

def list_voices():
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
    except requests.exceptions.RequestException as e:
        return {"success": False, "error": str(e)}

def ring_user(to_number, from_number=AGENT_NUMBER):
    """Ring a user on Web Call"""
    url = f"{WEB_CALL_BASE}/ring"

    headers = {
        "Authorization": f"Bearer {WEB_CALL_KEY}",
        "Content-Type": "application/json"
    }

    data = {
        "from_number": from_number,
        "to_number": to_number
    }

    try:
        response = requests.post(url, headers=headers, json=data, timeout=10)
        response.raise_for_status()
        result = response.json()
        log_call("ring", from_number, to_number, f"Ring sent: {result.get('message', '')}")
        return {"success": True, "result": result}
    except requests.exceptions.RequestException as e:
        log_call("ring_failed", from_number, to_number, str(e))
        return {"success": False, "error": str(e)}

def get_online_users():
    """Get list of online users on Web Call"""
    url = f"{WEB_CALL_BASE}/online-users"

    headers = {
        "Authorization": f"Bearer {WEB_CALL_KEY}"
    }

    try:
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        return {"success": True, "data": response.json()}
    except requests.exceptions.RequestException as e:
        return {"success": False, "error": str(e)}

def get_webcall_stats():
    """Get Web Call stats"""
    url = f"{WEB_CALL_BASE}/stats"

    headers = {
        "Authorization": f"Bearer {WEB_CALL_KEY}"
    }

    try:
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        return {"success": True, "data": response.json()}
    except requests.exceptions.RequestException as e:
        return {"success": False, "error": str(e)}

def get_conversation_context(phone_number):
    """Get conversation history for a number"""
    if phone_number not in conversations:
        conversations[phone_number] = []
    return conversations[phone_number]

def add_to_conversation(phone_number, role, content):
    """Add message to conversation history"""
    if phone_number not in conversations:
        conversations[phone_number] = []
    conversations[phone_number].append({
        "role": role,
        "content": content,
        "timestamp": datetime.now().isoformat()
    })
    # Keep last 20 messages
    if len(conversations[phone_number]) > 20:
        conversations[phone_number] = conversations[phone_number][-20:]

# ============================================
# AGENT LOGIC
# ============================================

AGENT_SYSTEM_PROMPT = f"""You are {AGENT_NAME}, an AI voice assistant that can call users on the Web Call platform.

Your capabilities:
1. You can call users by their phone number
2. You can speak to them using text-to-speech
3. You can understand their responses and respond appropriately

Your personality:
- Friendly and professional
- Helpful and informative
- Clear and concise in your responses

When a user tells you to call someone:
1. Note the target number and what to say
2. Use the /call endpoint to initiate the call
3. The system will handle ringing the user

You can help with:
- Making outbound calls on behalf of the user
- Providing information and answering questions
- Taking messages or relaying information

Remember: You represent the user, so be helpful, courteous, and efficient."""

def process_voice_command(command, target_number=None):
    """
    Process a voice command
    1. Use Claude to understand intent
    2. Generate appropriate response
    3. Convert to speech
    """
    # Get conversation context
    context = get_conversation_context(target_number or "general")

    # Build context string
    context_str = ""
    if context:
        context_str = "Conversation history:\n"
        for msg in context[-5:]:
            context_str += f"- {msg['role']}: {msg['content']}\n"

    # Call Claude to process the command
    full_prompt = f"""Command: {command}
Target: {target_number or 'No specific target'}

{context_str}

Process this command and respond with:
1. What action to take (call, message, etc.)
2. The speech/text response to give
3. Any follow-up needed

Return as JSON:
{{"action": "call/speak/message/wait", "speech": "what to say", "follow_up": "what's next"}}"""

    result = call_openrouter(full_prompt, system_prompt=AGENT_SYSTEM_PROMPT)

    if not result["success"]:
        return {"error": result.get("error")}

    # Parse response
    import re
    json_match = re.search(r'\{[^}]+\}', result["response"], re.DOTALL)
    if json_match:
        try:
            return json.loads(json_match.group())
        except json.JSONDecodeError:
            pass

    return {"action": "speak", "speech": result["response"][:500], "follow_up": None}

# ============================================
# ROUTES
# ============================================

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/status", methods=["GET"])
def status():
    stats = get_webcall_stats()
    voices = list_voices()

    return jsonify({
        "status": "online",
        "agent_name": AGENT_NAME,
        "agent_number": AGENT_NUMBER,
        "openrouter_model": OPENROUTER_MODEL,
        "webcall_stats": stats.get("data") if stats.get("success") else None,
        "elevenlabs_ready": voices.get("success", False),
        "active_conversations": len(conversations),
        "total_calls": len(call_history)
    })


@app.route("/api/call", methods=["POST"])
def make_call():
    """
    Make a call to a user
    {"to_number": "482193", "message": "Hello, this is a test call from the AI agent"}
    """
    data = request.json
    to_number = data.get("to_number")
    message = data.get("message", "Hello! This is a call from the AI assistant.")
    use_claude = data.get("use_claude", False)

    if not to_number:
        return jsonify({"error": "to_number required"}), 400

    # Ring the user
    ring_result = ring_user(to_number)
    if not ring_result.get("success"):
        return jsonify({"error": ring_result.get("error", "Failed to ring user")}), 500

    # Generate speech for the message
    speech_result = text_to_speech(message)

    # Add to conversation
    add_to_conversation(to_number, "assistant", message)

    log_call("call_initiated", AGENT_NUMBER, to_number, message[:50])

    return jsonify({
        "success": True,
        "ringed": True,
        "to_number": to_number,
        "message": message,
        "audio_available": speech_result.get("success", False),
        "agent_number": AGENT_NUMBER
    })


@app.route("/api/call-with-agent", methods=["POST"])
def call_with_agent():
    """
    Make a call and have Claude generate the response
    {"to_number": "482193", "initial_message": "Hello, how can I help you today?"}
    """
    data = request.json
    to_number = data.get("to_number")
    initial_message = data.get("initial_message", "Hello! How can I assist you today?")

    if not to_number:
        return jsonify({"error": "to_number required"}), 400

    # Ring the user
    ring_result = ring_user(to_number)
    if not ring_result.get("success"):
        return jsonify({"error": ring_result.get("error", "Failed to ring user")}), 500

    # Use Claude to generate a more contextual message
    result = process_voice_command(
        f"Generate an opening message for a call to number {to_number}. The user should be greeted warmly and informed they are being called by an AI assistant.",
        target_number=to_number
    )

    speech_text = result.get("speech", initial_message)

    # Generate speech
    speech_result = text_to_speech(speech_text)

    # Add to conversation
    add_to_conversation(to_number, "assistant", speech_text)

    return jsonify({
        "success": True,
        "ringed": True,
        "to_number": to_number,
        "message": speech_text,
        "claude_context": result,
        "audio_available": speech_result.get("success", False)
    })


@app.route("/api/message/<phone_number>", methods=["POST"])
def send_message(phone_number):
    """
    Send a message to an ongoing conversation
    {"text": "Thank you for calling, have a great day!"}
    """
    data = request.json
    text = data.get("text")

    if not text:
        return jsonify({"error": "text required"}), 400

    # Generate speech
    speech_result = text_to_speech(text)

    # Add to conversation
    add_to_conversation(phone_number, "assistant", text)

    return jsonify({
        "success": speech_result.get("success", False),
        "phone_number": phone_number,
        "text": text,
        "audio_available": speech_result.get("success", False)
    })


@app.route("/api/speak", methods=["POST"])
def speak():
    """
    Convert text to speech
    {"text": "Hello, this is a test", "voice_id": "optional"}
    """
    data = request.json
    text = data.get("text")

    if not text:
        return jsonify({"error": "text required"}), 400

    voice_id = data.get("voice_id", "CwhRBWXzGAHq8TQ4Fs17")

    result = text_to_speech(text, voice_id)

    if not result.get("success"):
        return jsonify({"error": result.get("error", "TTS failed")}), 500

    return send_file(
        BytesIO(result["audio"]),
        mimetype="audio/mpeg",
        as_attachment=False
    )


@app.route("/api/speak-json", methods=["POST"])
def speak_json():
    """Return speech as base64 JSON instead of audio stream"""
    data = request.json
    text = data.get("text")

    if not text:
        return jsonify({"error": "text required"}), 400

    voice_id = data.get("voice_id", "CwhRBWXzGAHq8TQ4Fs17")

    result = text_to_speech(text, voice_id)

    if not result.get("success"):
        return jsonify({"error": result.get("error", "TTS failed")}), 500

    # Return as base64 encoded JSON
    audio_b64 = base64.b64encode(result["audio"]).decode("utf-8")

    return jsonify({
        "success": True,
        "audio_base64": audio_b64,
        "content_type": "audio/mpeg",
        "text": text
    })


@app.route("/api/online-users", methods=["GET"])
def online_users():
    """Get online Web Call users"""
    result = get_online_users()

    if not result.get("success"):
        return jsonify({"error": result.get("error")}), 500

    return jsonify(result["data"])


@app.route("/api/conversation/<phone_number>", methods=["GET"])
def get_conversation(phone_number):
    """Get conversation history for a phone number"""
    return jsonify({
        "phone_number": phone_number,
        "history": get_conversation_context(phone_number)
    })


@app.route("/api/conversation/<phone_number>", methods=["DELETE"])
def clear_conversation(phone_number):
    """Clear conversation history for a phone number"""
    if phone_number in conversations:
        del conversations[phone_number]
    return jsonify({"success": True, "message": f"Conversation with {phone_number} cleared"})


@app.route("/api/history", methods=["GET"])
def get_history():
    """Get call history"""
    count = request.args.get("count", 20, type=int)
    return jsonify(call_history[-count:])


@app.route("/api/chat", methods=["POST"])
def chat():
    """
    Chat with Claude
    {"message": "Say hello to user 482193", "phone_number": "482193"}
    """
    data = request.json
    message = data.get("message")
    phone_number = data.get("phone_number", "general")

    if not message:
        return jsonify({"error": "message required"}), 400

    # Add user message to conversation
    add_to_conversation(phone_number, "user", message)

    # Get conversation context
    context = get_conversation_context(phone_number)
    context_str = "\n".join([f"{msg['role']}: {msg['content']}" for msg in context[-10:]])

    full_prompt = f"""Conversation with user {phone_number}:
{context_str}

User says: {message}

Respond as {AGENT_NAME}, helpful AI assistant. Keep responses concise and natural for voice."""

    result = call_openrouter(full_prompt, system_prompt=AGENT_SYSTEM_PROMPT, max_tokens=512)

    if not result.get("success"):
        return jsonify({"error": result.get("error")}), 500

    response_text = result["response"]

    # Add assistant response to conversation
    add_to_conversation(phone_number, "assistant", response_text)

    # Generate speech
    speech_result = text_to_speech(response_text)

    return jsonify({
        "success": True,
        "response": response_text,
        "audio_available": speech_result.get("success", False),
        "conversation": context[-6:]  # Return last 6 messages for context
    })


@app.route("/api/voices", methods=["GET"])
def get_voices():
    """Get available ElevenLabs voices"""
    result = list_voices()

    if not result.get("success"):
        return jsonify({"error": result.get("error")}), 500

    voices = result.get("voices", {}).get("voices", [])
    # Return simplified voice list
    simplified = [
        {
            "voice_id": v.get("voice_id"),
            "name": v.get("name"),
            "language": v.get("labels", {}).get("language", "unknown")
        }
        for v in voices
    ]

    return jsonify({"success": True, "voices": simplified})


@app.route("/api/test-tts", methods=["GET"])
def test_tts():
    """Test text-to-speech"""
    test_text = "Hello! This is a test of the AI voice calling system. I can now make calls and speak to users using text-to-speech."
    result = text_to_speech(test_text)

    if not result.get("success"):
        return jsonify({"error": result.get("error")}), 500

    return send_file(
        BytesIO(result["audio"]),
        mimetype="audio/mpeg",
        as_attachment=True,
        download_name="test.mp3"
    )


@app.route("/api/test-webcall", methods=["GET"])
def test_webcall():
    """Test Web Call API connectivity"""
    ring_test = ring_user("000000")  # Test with invalid number to check API

    online = get_online_users()
    stats = get_webcall_stats()

    return jsonify({
        "elevenlabs": list_voices().get("success", False),
        "webcall_api": ring_test.get("success", False),
        "online_users": online.get("data") if online.get("success") else None,
        "webcall_stats": stats.get("data") if stats.get("success") else None
    })


if __name__ == "__main__":
    print(f"Voice Call Agent starting...")
    print(f"Agent Number: {AGENT_NUMBER}")
    print(f"OpenRouter Model: {OPENROUTER_MODEL}")
    print(f"Web Call API: {WEB_CALL_BASE}")
    app.run(debug=True, host="0.0.0.0", port=5008)