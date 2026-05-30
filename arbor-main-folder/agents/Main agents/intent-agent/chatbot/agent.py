"""
Chatbot - Semantic Intent Detection from Chat
Uses Claude AI to understand user messages and route to appropriate service
"""

import os
import json
import sys
from flask import Flask, jsonify, request, render_template

# Import Claude utils from parent directory
sys.path.insert(0, "C:/Users/User/Downloads/Arbor/arbor-main-folder/agents/Main agents")
from claude_utils import call_claude

app = Flask(__name__)

# Intent definitions with example phrases
INTENTS = {
    "order_food": {
        "name": "Order Food",
        "examples": [
            "i'm hungry", "so hungry", "want to eat", "need food", "food please",
            "order biryani", "hungry", "eat something", "buy food", "get biryani",
            "dinner", "lunch", "breakfast", "meal", "restaurant", "biryani", "pizza", "burger"
        ],
        "action": "navigate_to_order"
    },
    "buy_medicine": {
        "name": "Buy Medicine",
        "examples": [
            "need medicine", "medicine sesh", "buy medicine", "pharmacy", "tablet",
            "get medicine", "medicine", "paracetamol", "pain killer", "headache",
            "fever", "cold", "cough", "allergy", "prescription"
        ],
        "action": "navigate_to_medicine"
    },
    "book_doctor": {
        "name": "Book Doctor",
        "examples": [
            "need doctor", "book doctor", "appointment", "see doctor", "checkup",
            "medical", "hospital", "doctor visit", "feeling sick", "not well",
            "consult", "specialist", "check up", "checkup"
        ],
        "action": "navigate_to_doctor"
    }
}


def detect_intent_semantic(user_message):
    """
    Use Claude AI to semantically detect user intent from natural chat message.
    Examples:
    - "so hungry" → order_food
    - "medicine sesh" → buy_medicine
    - "headache" → buy_medicine
    - "need a checkup" → book_doctor
    """
    examples_text = "\n".join([f"- {ex}" for intent, data in INTENTS.items() for ex in data["examples"][:5]])

    prompt = f"""You are a conversational intent detector. A user sent this message:
"{user_message}"

Based on the meaning, which intent does this match?
Intents:
{json.dumps({k: v["name"] for k, v in INTENTS.items()}, indent=2)}

Example phrases for each intent:
{examples_text}

Return ONLY a valid JSON object with this exact format:
{{"intent": "order_food|buy_medicine|book_doctor", "confidence": "high|medium|low", "reasoning": "brief explanation why this matches"}}

Rules:
- Be flexible with language/slang
- "hungry", "food", "eat" → order_food
- "medicine", "pharmacy", "tablet", "pain", "fever" → buy_medicine
- "doctor", "appointment", "checkup", "sick" → book_doctor
- If truly unsure, default to "order_food" with "medium" confidence"""

    result = call_claude(prompt, max_tokens=200)

    print(f"[Chatbot] Claude response: {result}")

    if result["success"]:
        response_text = result["response"].strip()
        # Remove markdown code blocks if present
        if response_text.startswith("```"):
            response_text = response_text.split("```")[1] if "```" in response_text else response_text
            # Remove language identifier if present (e.g., ```json)
            response_text = response_text.split("\n", 1)[-1] if "\n" in response_text else response_text
            response_text = response_text.strip()

        try:
            intent_data = json.loads(response_text)
            return {
                "success": True,
                "message": user_message,
                "detected_intent": intent_data.get("intent"),
                "intent_name": INTENTS.get(intent_data.get("intent", ""), {}).get("name", "Unknown"),
                "confidence": intent_data.get("confidence", "medium"),
                "reasoning": intent_data.get("reasoning", ""),
                "action": INTENTS.get(intent_data.get("intent", ""), {}).get("action", "")
            }
        except json.JSONDecodeError:
            pass

    # Fallback: simple keyword matching
    return fallback_keyword_detection(user_message)


def fallback_keyword_detection(message):
    """Fallback keyword-based intent detection"""
    msg = message.lower()

    # Food keywords
    food_words = ["hungry", "eat", "food", "biryani", "pizza", "burger", "restaurant", "meal", "lunch", "dinner", "breakfast"]
    # Medicine keywords
    med_words = ["medicine", "medication", "tablet", "pill", "pharmacy", "pain", "fever", "cold", "cough", "headache", "allergy", "prescription", "drug"]
    # Doctor keywords
    doc_words = ["doctor", "appointment", "hospital", "checkup", "sick", "feel", "consult", "specialist"]

    scores = {"order_food": 0, "buy_medicine": 0, "book_doctor": 0}

    for word in food_words:
        if word in msg:
            scores["order_food"] += 1
    for word in med_words:
        if word in msg:
            scores["buy_medicine"] += 1
    for word in doc_words:
        if word in msg:
            scores["book_doctor"] += 1

    max_score = max(scores.values())
    if max_score == 0:
        return {
            "success": True,
            "message": message,
            "detected_intent": "order_food",
            "confidence": "low",
            "reasoning": "Fallback: defaulting to food",
            "fallback": True
        }

    for intent, score in scores.items():
        if score == max_score:
            return {
                "success": True,
                "message": message,
                "detected_intent": intent,
                "intent_name": INTENTS[intent]["name"],
                "confidence": "medium" if max_score > 1 else "low",
                "reasoning": f"Keyword match found ({scores})",
                "fallback": True
            }


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/chat", methods=["POST"])
def chat():
    """
    Main chat endpoint - receives user message, returns detected intent
    {"message": "I'm so hungry"}
    """
    data = request.json
    user_message = data.get("message", "")

    if not user_message:
        return jsonify({"success": False, "error": "No message provided"}), 400

    result = detect_intent_semantic(user_message)
    return jsonify(result)


@app.route("/api/intents", methods=["GET"])
def get_intents():
    """Get all available intents"""
    return jsonify({
        "intents": {k: {"name": v["name"], "action": v["action"]} for k, v in INTENTS.items()},
        "example_responses": [
            "I'm hungry",
            "Need some medicine",
            "Book me a doctor"
        ]
    })


@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({"status": "online", "service": "chatbot", "ai": "claude-haiku-4.5"})


if __name__ == "__main__":
    print("Chatbot started - semantic intent detection from chat")
    app.run(debug=True, host="0.0.0.0", port=5011)