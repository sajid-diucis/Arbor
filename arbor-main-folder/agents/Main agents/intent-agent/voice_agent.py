"""
Voice Agent - Bengali AI Voice Assistant for Routine Monitoring
Uses OpenRouter (Claude Sonnet 4.6) for AI + ElevenLabs for Bengali TTS
Acts as pregnant mother with discomfort symptoms
"""

import os
import json
import requests
import threading
from flask import Flask, jsonify, request, render_template, Response
from datetime import datetime

import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

app = Flask(__name__)

# API Keys
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY")

# Patient persona
PATIENT_PERSONA = {
    "name": "আয়েশা বেগম (Ayesha Begum)",
    "age": 26,
    "pregnancy_week": 29,
    "condition": "Mild discomfort - dehydration, poor nutrition, belly pain",
    "speech_impaired": True,
    "language": "Bengali",
    "symptoms": ["dehydration", "poor appetite", "belly pain", "fatigue"],
    "background": "গর্ভবতী মা, প্রথম গর্ভধারণ, কথা বলতে কষ্ট হয়, পেটে ব্যথা, শরীর দুর্বল"
}

# Doctor conversation context
DOCTOR_CONTEXT = """আপনি একজন ডাক্তার। আয়েশা বেগম (২৬ বছর, ২৯ সপ্তাহের গর্ভবতী) আপনার সাথে কথা বলছেন।
সে স্পিচ-ইম্পেয়ার্ড (কথা বলতে কষ্ট হয়)। তার সমস্যা:
- শরীরে পানি কম (dehydration)
- ঠিকমতো খেতে পারছে না
- পেটে ব্যথা আছে
- দুর্বল বোধ করছে

আপনি ধৈর্য সহকারে সহজ বাংলায় কথা বলুন। প্রতি বাক্যে ২০-৩০ শব্দের বেশি নয়।"""

# Voice agent conversation history
voice_sessions = {}

@app.route("/")
def index():
    return render_template("voice_index.html")

@app.route("/api/voice/health", methods=["GET"])
def voice_health():
    return jsonify({"status": "online", "service": "voice-agent", "model": "claude-sonnet-4.6"})

@app.route("/api/voice/start", methods=["POST"])
def start_conversation():
    """Start a new voice conversation session"""
    data = request.json or {}
    session_id = data.get("session_id", f"voice_{datetime.now().strftime('%Y%m%d%H%M%S')}")

    # Initialize session
    voice_sessions[session_id] = {
        "messages": [],
        "patient_symptoms": data.get("symptoms", PATIENT_PERSONA["symptoms"]),
        "started_at": datetime.now().isoformat()
    }

    # Welcome message from patient (in Bengali)
    welcome = "আসসালামু আলাইকুম... আমি আয়েশা... আমার পেটে ব্যথা হচ্ছে... শরীর অনেক দুর্বল লাগছে..."

    return jsonify({
        "success": True,
        "session_id": session_id,
        "welcome_message": welcome,
        "patient": PATIENT_PERSONA
    })

@app.route("/api/voice/chat", methods=["POST"])
def voice_chat():
    """Process doctor message and return patient response"""
    data = request.get_json(force=True, silent=True)
    if data is None:
        return jsonify({"error": "Invalid JSON"}), 400
    session_id = data.get("session_id", "default")
    doctor_message = data.get("message", "")

    if not doctor_message:
        return jsonify({"error": "Message required"}), 400

    # Initialize session if not exists
    if session_id not in voice_sessions:
        voice_sessions[session_id] = {
            "messages": [],
            "patient_symptoms": PATIENT_PERSONA["symptoms"],
            "started_at": datetime.now().isoformat()
        }

    session = voice_sessions[session_id]

    # Build conversation context
    conversation_history = session["messages"][-6:] if session["messages"] else []

    # Create prompt for Claude via OpenRouter
    messages_context = [
        {"role": "system", "content": DOCTOR_CONTEXT}
    ]

    # Add conversation history
    for msg in conversation_history:
        role = "assistant" if msg.get("is_patient") else "user"
        messages_context.append({"role": role, "content": msg.get("text", "")})

    # Add doctor message
    messages_context.append({"role": "user", "content": doctor_message})

    # Call OpenRouter API
    try:
        response = requests.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                "Content-Type": "application/json",
                "HTTP-Referer": "http://localhost:5008",
                "X-Title": "Voice Agent - Bengali Patient"
            },
            json={
                "model": "anthropic/claude-sonnet-4.6",
                "messages": messages_context,
                "max_tokens": 200,
                "temperature": 0.8
            },
            timeout=15
        )

        result = response.json()
        if "choices" in result and len(result["choices"]) > 0:
            patient_response = result["choices"][0]["message"]["content"].strip()
        else:
            patient_response = "আমি বুঝতে পারছি না... আবার বলুন..."

    except Exception as e:
        print(f"OpenRouter error: {e}")
        patient_response = "আমি একটু কষ্ট বোধ করছি... আবার বলুন..."

    # Store in conversation history
    session["messages"].append({"text": doctor_message, "is_patient": False})
    session["messages"].append({"text": patient_response, "is_patient": True})

    # Generate audio with ElevenLabs
    try:
        audio_url = generate_elevenlabs_audio(patient_response)
    except Exception as e:
        print(f"Audio generation failed: {e}")
        audio_url = None

    return jsonify({
        "success": True,
        "patient_message": patient_response,
        "audio_url": audio_url,
        "session_id": session_id
    })

@app.route("/api/voice/history/<session_id>", methods=["GET"])
def get_conversation_history(session_id):
    """Get conversation history for a session"""
    if session_id in voice_sessions:
        return jsonify({
            "session_id": session_id,
            "messages": voice_sessions[session_id]["messages"]
        })
    return jsonify({"error": "Session not found"}), 404

def generate_elevenlabs_audio(text, voice_id="FDQcYNtvPtQjNlTyU3du"):
    """Generate Bengali audio using ElevenLabs"""
    try:
        # ElevenLabs API for Bengali voice
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"

        headers = {
            "Accept": "audio/mpeg",
            "Content-Type": "application/json",
            "xi-api-key": ELEVENLABS_API_KEY
        }

        data = {
            "text": text,
            "model_id": "eleven_multilingual_v2",
            "voice_settings": {
                "stability": 0.3,
                "similarity_boost": 1.0,
                "style": 1.0,
                "use_speaker_boost": True
            }
        }

        response = requests.post(url, json=data, headers=headers, timeout=10)

        if response.ok:
            # Save audio file
            audio_dir = os.path.join(os.path.dirname(__file__), "static", "audio")
            os.makedirs(audio_dir, exist_ok=True)

            filename = f"response_{datetime.now().strftime('%Y%m%d%H%M%S')}.mp3"
            filepath = os.path.join(audio_dir, filename)

            with open(filepath, "wb") as f:
                f.write(response.content)

            return f"/static/audio/{filename}"
    except Exception as e:
        print(f"ElevenLabs error: {e}")

    return None

if __name__ == "__main__":
    from werkzeug.serving import run_simple
    run_simple("0.0.0.0", 5008, app, use_reloader=False, threaded=True, processes=1)