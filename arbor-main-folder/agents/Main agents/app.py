"""
Main Agent Hub - Routes between Intent Agent and SuperAgent
Provides unified entry point for the agent system
"""

from flask import Flask, jsonify, redirect

app = Flask(__name__)

@app.route("/")
def index():
    return jsonify({
        "name": "Arbor Main Agent",
        "services": {
            "intent_agent": "http://localhost:5007",
            "super_agent": "http://localhost:5008"
        },
        "message": "Use /intent for intent identification, /super for task execution"
    })

@app.route("/intent")
def go_to_intent():
    """Redirect to Intent Agent dashboard"""
    return redirect("http://localhost:5007")

@app.route("/super")
def go_to_super():
    """Redirect to SuperAgent dashboard"""
    return redirect("http://localhost:5008")

@app.route("/api/health")
def health():
    return jsonify({"status": "online", "service": "main-hub"})

if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5009)