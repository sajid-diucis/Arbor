"""
Intent Agent - Simple Intent Identification & Routing
Only identifies 3 intents: order food, buy medicine, book doctor
"""

import os
import json
import re
from flask import Flask, jsonify, request, render_template

app = Flask(__name__)

# Intent definitions - simple and clear
INTENTS = {
    "order_food": {
        "name": "Order Food",
        "description": "Order food from restaurant",
        "icon": "restaurant",
        "action": "navigate_to_order",
        "target": "superagent",
        "endpoint": "/api/execute/food"
    },
    "buy_medicine": {
        "name": "Buy Medicine",
        "description": "Find and buy cheapest medicine",
        "icon": "medicine",
        "action": "navigate_to_medicine",
        "target": "superagent",
        "endpoint": "/api/execute/medicine"
    },
    "book_doctor": {
        "name": "Book Doctor",
        "description": "Book a doctor appointment",
        "icon": "doctor",
        "action": "navigate_to_doctor",
        "target": "superagent",
        "endpoint": "/api/execute/doctor"
    }
}

# Keyword mappings for intent detection
INTENT_KEYWORDS = {
    "order_food": ["order food", "hungry", "eat", "biryani", "restaurant", "meal", "lunch", "dinner", "breakfast", "food", "want to eat"],
    "buy_medicine": ["medicine", "medication", "tablet", "capsule", "pharmacy", "drug", "prescription", "buy medicine", "cheap medicine", "need medicine"],
    "book_doctor": ["doctor", "appointment", "checkup", "see doctor", "medical", "hospital", "book doctor", "doctor visit", "need doctor"]
}


def identify_intent(query):
    """Simple keyword-based intent identification"""
    query_lower = query.lower().strip()

    # Score each intent
    scores = {}
    for intent_key, keywords in INTENT_KEYWORDS.items():
        score = 0
        for keyword in keywords:
            if keyword in query_lower:
                score += 1
        scores[intent_key] = score

    # Find highest scoring intent
    max_score = max(scores.values()) if scores else 0

    if max_score > 0:
        for intent_key, score in scores.items():
            if score == max_score:
                return {
                    "success": True,
                    "intent": intent_key,
                    "intent_name": INTENTS[intent_key]["name"],
                    "confidence": "high" if max_score >= 2 else "medium",
                    "query": query,
                    "action": INTENTS[intent_key]["action"]
                }

    return {
        "success": False,
        "error": "Could not identify intent. Please select an intent from the dashboard.",
        "query": query
    }


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/intents", methods=["GET"])
def get_intents():
    """Get all available intents"""
    return jsonify({
        "intents": INTENTS
    })


@app.route("/api/identify", methods=["POST"])
def identify():
    """Identify intent from query"""
    data = request.json
    query = data.get("query", "")

    if not query:
        return jsonify({"error": "Query required"}), 400

    result = identify_intent(query)
    return jsonify(result)


@app.route("/api/trigger/<intent_key>", methods=["POST"])
def trigger_intent(intent_key):
    """Trigger an intent directly (from dashboard)"""
    if intent_key not in INTENTS:
        return jsonify({"error": "Invalid intent"}), 400

    intent = INTENTS[intent_key]
    return jsonify({
        "success": True,
        "intent": intent_key,
        "intent_name": intent["name"],
        "action": intent["action"],
        "target": intent["target"],
        "endpoint": intent["endpoint"],
        "message": f"Intent '{intent['name']}' triggered"
    })


@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({"status": "online", "service": "intent-agent"})


if __name__ == "__main__":
    from werkzeug.serving import run_simple
    run_simple("0.0.0.0", 5007, app, use_reloader=False, threaded=True)