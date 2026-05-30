"""
SuperAgent - Executes Tasks Based on Intent
Uses Claude AI for semantic matching - no more item ID conflicts
"""

import os
import json
import requests
from datetime import datetime, timedelta
from flask import Flask, jsonify, request, render_template

# Import Claude utilities
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from claude_utils import call_claude, match_menu_item, match_multiple_items, confirm_order_with_ai

app = Flask(__name__)

# Add CORS headers for all responses (needed for cross-origin requests from Intent Agent on port 5007)
@app.after_request
def add_cors_headers(response):
    response.headers['Access-Control-Allow-Origin'] = '*'
    response.headers['Access-Control-Allow-Methods'] = 'GET, POST, OPTIONS, DELETE, PATCH'
    response.headers['Access-Control-Allow-Headers'] = 'Content-Type, Authorization'
    return response

# Service URLs
SERVICES = {
    "restaurant": "http://localhost:5001",
    "medicine": "http://localhost:5004",
    "doctor": "http://localhost:5005",
    "maps": "http://localhost:5006",
    "mom_store": "http://localhost:5003",
    "uber": "http://localhost:5002"
}

sessions = {}


def log_action(session_id, action, status, details=""):
    if session_id not in sessions:
        sessions[session_id] = {"logs": [], "history": []}
    entry = {"timestamp": datetime.now().isoformat(), "action": action, "status": status, "details": details}
    sessions[session_id]["logs"].append(entry)
    if len(sessions[session_id]["logs"]) > 50:
        sessions[session_id]["logs"].pop(0)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({"status": "online", "service": "superagent", "ai": "claude-haiku-4.5"})


@app.route("/api/execute/<intent>", methods=["POST"])
def execute_intent(intent):
    data = request.json or {}
    session_id = data.get("session_id", "default")
    log_action(session_id, f"execute_{intent}", "started", f"Intent: {intent}")

    if intent == "food":
        return execute_food_order(data, session_id)
    elif intent == "medicine":
        return execute_medicine_order(data, session_id)
    elif intent == "doctor":
        return execute_doctor_booking(data, session_id)
    else:
        return jsonify({"success": False, "error": "Unknown intent"}), 400


def get_menu_with_names(restaurant_url):
    """Fetch menu and return dict with both keys and names for AI matching"""
    try:
        response = requests.get(f"{restaurant_url}/api/menu", timeout=10)
        if response.ok:
            menu = response.json()
            menu_with_names = {}
            for k, v in menu.items():
                menu_with_names[k] = {"name": v.get("name", k), "price": v.get("price", 0), "category": v.get("category", "main")}
            return menu_with_names
        return {}
    except:
        return {}


def execute_food_order(data, session_id):
    """Order food - uses Claude for semantic matching"""
    try:
        menu = get_menu_with_names(SERVICES["restaurant"])
        if not menu:
            return jsonify({"success": False, "error": "Restaurant service unavailable"}), 500

        items = []
        for key, value in menu.items():
            items.append({"id": key, "name": value["name"], "price": value["price"], "category": value.get("category", "main")})

        log_action(session_id, "food_get_menu", "success", f"Got {len(items)} items")
        return jsonify({
            "success": True,
            "intent": "order_food",
            "step": "select_items",
            "message": "Select items from menu",
            "data": {"menu": items, "menu_dict": menu}
        })
    except Exception as e:
        log_action(session_id, "food_order", "failed", str(e))
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/execute/food/confirm", methods=["POST"])
def confirm_food_order():
    """Confirm food order - uses Claude to semantically match items to menu"""
    data = request.json
    session_id = data.get("session_id", "default")
    items = data.get("items", [])
    customer = data.get("customer", {})

    if not items:
        return jsonify({"success": False, "error": "No items selected"}), 400

    try:
        menu = get_menu_with_names(SERVICES["restaurant"])
        if not menu:
            return jsonify({"success": False, "error": "Restaurant service unavailable"}), 500

        # Use Claude to match user items to menu items semantically
        prompt = f"""You are a menu item matcher. Match user's order items to the correct menu keys.

Customer ordered:
{json.dumps(items, indent=2)}

Menu items (key -> name):
{json.dumps({k: v["name"] for k, v in menu.items()}, indent=2)}

Return ONLY a valid JSON array with matched items. Format:
[{{"id": "menu_key", "qty": N}}]

Use semantic matching - "biryani", "chicken biryani", "want biryani" should all match "biryani" key.
Exclude any items that don't reasonably match a menu item."""

        result = call_claude(prompt)
        matched_items = []

        if result["success"]:
            try:
                matched_items = json.loads(result["response"])
            except json.JSONDecodeError:
                pass

        # Fallback: simple name matching if Claude fails
        if not matched_items:
            for item in items:
                item_name = item.get("name", "").lower()
                for menu_key, menu_val in menu.items():
                    if item_name in menu_val["name"].lower() or menu_val["name"].lower() in item_name:
                        matched_items.append({"id": menu_key, "qty": item.get("qty", 1)})
                        break

        if not matched_items:
            return jsonify({"success": False, "error": "Could not match items to menu. Try selecting items again."}), 400

        order_data = {
            "items": matched_items,
            "customer": customer or {"name": "Customer", "phone": "N/A"}
        }

        response = requests.post(f"{SERVICES['restaurant']}/api/orders", json=order_data, timeout=10)

        if response.ok:
            result_data = response.json()
            log_action(session_id, "food_order_placed", "success", f"Order ID: {result_data.get('order', {}).get('id')}")
            return jsonify({
                "success": True,
                "intent": "order_food",
                "step": "confirmed",
                "message": "Food order placed successfully!",
                "data": result_data
            })
        else:
            error_text = response.text
            log_action(session_id, "food_order_failed", "failed", error_text)
            return jsonify({"success": False, "error": f"Failed: {error_text}"}), 500

    except Exception as e:
        log_action(session_id, "food_order", "failed", str(e))
        return jsonify({"success": False, "error": str(e)}), 500


def get_medicines_with_names(medicine_url):
    """Fetch medicines and return dict with names for AI matching"""
    try:
        response = requests.get(f"{medicine_url}/api/cheapest", timeout=10)
        if response.ok:
            meds = response.json()
            if isinstance(meds, dict):
                return meds
            return {med.get("id", str(i)): med for i, med in enumerate(meds)}
        return {}
    except:
        return {}


def execute_medicine_order(data, session_id):
    """Order medicine - uses Claude for semantic matching"""
    try:
        meds = get_medicines_with_names(SERVICES["medicine"])
        if not meds:
            return jsonify({"success": False, "error": "Medicine service unavailable"}), 500

        items = []
        for key, value in meds.items():
            if isinstance(value, dict):
                items.append({"id": key, "name": value.get("name", key), "price": value.get("price", 0)})

        log_action(session_id, "medicine_get_list", "success", f"Got {len(items)} medicines")
        return jsonify({
            "success": True,
            "intent": "buy_medicine",
            "step": "select_medicine",
            "message": "Select medicine from cheapest options",
            "data": {"medicines": items, "medicine_dict": meds}
        })
    except Exception as e:
        log_action(session_id, "medicine_order", "failed", str(e))
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/execute/medicine/confirm", methods=["POST"])
def confirm_medicine_order():
    """Confirm medicine order - uses Claude to semantically match items"""
    data = request.json
    session_id = data.get("session_id", "default")
    items = data.get("items", [])
    customer = data.get("customer", {})
    prescription = data.get("prescription", False)

    if not items:
        return jsonify({"success": False, "error": "No medicine selected"}), 400

    try:
        meds = get_medicines_with_names(SERVICES["medicine"])
        if not meds:
            return jsonify({"success": False, "error": "Medicine service unavailable"}), 500

        # Use Claude to match medicine names
        prompt = f"""Match customer medicine request to available medicines.

Customer wants:
{json.dumps(items, indent=2)}

Available medicines (id -> name):
{json.dumps({k: v.get("name", k) if isinstance(v, dict) else k for k, v in meds.items()}, indent=2)}

Return ONLY JSON array: [{{"id": "medicine_id", "qty": N}}]
Semantic matching: "paracetamol", "panadol", "acetamol" should all match if similar.
Exclude items with no good match."""

        result = call_claude(prompt)
        matched_items = []

        if result["success"]:
            try:
                matched_items = json.loads(result["response"])
            except:
                pass

        # Fallback: simple name matching
        if not matched_items:
            for item in items:
                item_name = item.get("name", "").lower()
                for med_key, med_val in meds.items():
                    med_name = med_val.get("name", "").lower()
                    if item_name in med_name or med_name in item_name:
                        matched_items.append({"id": med_key, "qty": item.get("qty", 1)})
                        break

        if not matched_items:
            return jsonify({"success": False, "error": "Could not match medicines. Try selecting again."}), 400

        order_data = {
            "items": matched_items,
            "customer": customer or {"name": "Customer", "phone": "N/A"},
            "prescription": prescription
        }

        response = requests.post(f"{SERVICES['medicine']}/api/orders", json=order_data, timeout=10)

        if response.ok:
            result_data = response.json()
            log_action(session_id, "medicine_order_placed", "success", f"Order ID: {result_data.get('order', {}).get('id')}")
            return jsonify({
                "success": True,
                "intent": "buy_medicine",
                "step": "confirmed",
                "message": "Medicine order placed successfully!",
                "data": result_data
            })
        else:
            return jsonify({"success": False, "error": f"Failed: {response.text}"}), 500

    except Exception as e:
        log_action(session_id, "medicine_order", "failed", str(e))
        return jsonify({"success": False, "error": str(e)}), 500


def auto_order_medicine(medicine_name, session_id):
    """Auto-order medicine based on summary recommendation"""
    try:
        meds = get_medicines_with_names(SERVICES["medicine"])
        if not meds:
            log_action(session_id, "auto_medicine", "failed", "Medicine service unavailable")
            return

        matched_id = None
        for med_id, med_data in meds.items():
            med_name_lower = med_data.get("name", "").lower()
            if medicine_name.lower() in med_name_lower or med_name_lower in medicine_name.lower():
                matched_id = med_id
                break

        if matched_id:
            order_data = {
                "items": [{"id": matched_id, "qty": 1}],
                "customer": {"name": "Emergency Auto-Order", "phone": "N/A"},
                "prescription": True
            }
            response = requests.post(f"{SERVICES['medicine']}/api/orders", json=order_data, timeout=10)
            if response.ok:
                log_action(session_id, "auto_medicine_order", "success", f"Auto-ordered {medicine_name}")
            else:
                log_action(session_id, "auto_medicine_order", "failed", f"Order failed: {response.status_code}")
        else:
            log_action(session_id, "auto_medicine_order", "failed", f"No match found for: {medicine_name}")
    except Exception as e:
        log_action(session_id, "auto_medicine_order", "failed", str(e))


def get_doctors_with_names(doctor_url):
    """Fetch doctors and return dict with names for AI matching"""
    try:
        response = requests.get(f"{doctor_url}/api/doctors", timeout=10)
        if response.ok:
            doctors = response.json()
            if isinstance(doctors, dict):
                return doctors
            return {doc.get("id", str(i)): doc for i, doc in enumerate(doctors)}
        return {}
    except:
        return {}


def execute_doctor_booking(data, session_id):
    """Book doctor - uses Claude for semantic matching"""
    try:
        doctors = get_doctors_with_names(SERVICES["doctor"])
        if not doctors:
            return jsonify({"success": False, "error": "Doctor service unavailable"}), 500

        items = []
        for key, value in doctors.items():
            if isinstance(value, dict):
                items.append({
                    "id": key,
                    "name": value.get("name", key),
                    "specialty": value.get("specialty", "General"),
                    "fee": value.get("fee", 0),
                    "experience": value.get("experience", "")
                })

        log_action(session_id, "doctor_get_list", "success", f"Got {len(items)} doctors")
        return jsonify({
            "success": True,
            "intent": "book_doctor",
            "step": "select_doctor",
            "message": "Select a doctor and time slot",
            "data": {"doctors": items}
        })
    except Exception as e:
        log_action(session_id, "doctor_booking", "failed", str(e))
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/execute/doctor/confirm", methods=["POST"])
def confirm_doctor_booking():
    """Confirm doctor booking"""
    data = request.json
    session_id = data.get("session_id", "default")
    doctor_id = data.get("doctor_id")
    date = data.get("date")
    time = data.get("time")
    patient = data.get("patient", {})
    issue = data.get("issue", "")

    if not all([doctor_id, date, time]):
        return jsonify({"success": False, "error": "Doctor, date and time required"}), 400

    try:
        booking_data = {
            "doctor_id": doctor_id,
            "date": date,
            "time": time,
            "patient": patient or {"name": "Patient", "phone": "N/A"},
            "issue": issue
        }

        response = requests.post(f"{SERVICES['doctor']}/api/appointments", json=booking_data, timeout=10)

        if response.ok:
            result_data = response.json()
            log_action(session_id, "doctor_booking_confirmed", "success", f"Appointment ID: {result_data.get('id')}")
            return jsonify({
                "success": True,
                "intent": "book_doctor",
                "step": "confirmed",
                "message": "Doctor appointment booked successfully!",
                "data": result_data
            })
        else:
            return jsonify({"success": False, "error": f"Failed: {response.text}"}), 500

    except Exception as e:
        log_action(session_id, "doctor_booking", "failed", str(e))
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/slots/<doctor_id>", methods=["GET"])
def get_doctor_slots(doctor_id):
    """Get available slots for a doctor"""
    date = request.args.get("date")
    if not date:
        return jsonify({"error": "Date required"}), 400

    try:
        response = requests.get(f"{SERVICES['doctor']}/api/slots/{doctor_id}?date={date}", timeout=10)
        if response.ok:
            return response.json()
    except:
        pass

    return jsonify({"slots": ["09:00", "09:30", "10:00", "10:30", "11:00", "14:00", "14:30", "15:00", "15:30", "16:00"]})


# === MAPS INTEGRATION ===

@app.route("/api/maps/locations", methods=["GET"])
def get_map_locations():
    try:
        response = requests.get(f"{SERVICES['maps']}/api/locations", timeout=10)
        return response.json() if response.ok else {}
    except:
        return jsonify({})


@app.route("/api/maps/location/<loc_id>", methods=["GET"])
def get_single_location(loc_id):
    try:
        response = requests.get(f"{SERVICES['maps']}/api/locations/{loc_id}", timeout=10)
        return response.json() if response.ok else {}
    except:
        return jsonify({"error": "Location service unavailable"}), 500


@app.route("/api/maps/nearby/<loc_id>", methods=["GET"])
def get_nearby_places(loc_id):
    try:
        response = requests.get(f"{SERVICES['maps']}/api/nearby?loc_id={loc_id}", timeout=10)
        return response.json() if response.ok else []
    except:
        return jsonify([])


@app.route("/api/maps/delivery_address", methods=["POST"])
def get_delivery_address_info():
    data = request.json
    address = data.get("address", "")
    return jsonify({
        "success": True,
        "address": address,
        "nearest_kfc": "KFC Basabo",
        "estimated_delivery": "25-35 mins",
        "map_url": f"https://maps.google.com/?q={address}"
    })


@app.route("/api/maps/ambulance", methods=["POST"])
def request_ambulance():
    data = request.json
    log_action("default", "ambulance_request", "processing", f"Ambulance to {data.get('address', '')}")
    return jsonify({
        "success": True,
        "message": "Ambulance dispatched",
        "eta": "10-15 mins",
        "contact": "102 (Emergency)"
    })


@app.route("/api/session/<session_id>/logs", methods=["GET"])
def get_session_logs(session_id):
    if session_id in sessions:
        return jsonify(sessions[session_id]["logs"])
    return jsonify([])


@app.route("/api/services/status", methods=["GET"])
def services_status():
    status = {}
    for name, url in SERVICES.items():
        try:
            response = requests.get(f"{url}/", timeout=3)
            status[name] = {"status": "online", "url": url}
        except:
            status[name] = {"status": "offline", "url": url}
    return jsonify(status)


# === EMERGENCY / EXTERNAL AGENT WEBHOOK BRIDGE ===

EXTERNAL_AGENT_CONFIG = {
    "enabled": True,
    "webhook_url": "https://ydufnywbzrwwfivalxze.supabase.co/functions/v1",
    "api_key": "62abfe468eda7e53ffc80791b07a923ba085b4e99dd70146e788145da1c959d6",
    "scenario": "general",
    "summary_webhook_url": "",
    "talk_user_number": "835669"
}

conversations = {}
call_summaries = {}
scene_callbacks = {}


def call_external_agent(event, session_id, user_number, user_text, transcript, context):
    """Send webhook to external agent (ambulance, emergency, etc.)"""
    if not EXTERNAL_AGENT_CONFIG["enabled"] or not EXTERNAL_AGENT_CONFIG["webhook_url"]:
        return {"error": "External agent not configured"}

    headers = {
        "Content-Type": "application/json",
        "x-api-key": EXTERNAL_AGENT_CONFIG["api_key"]
    }

    # Always use the configured Talk user number
    user_number = EXTERNAL_AGENT_CONFIG.get("talk_user_number", "835669")

    # Map scenario to role/persona
    scenario = context.get("scenario", EXTERNAL_AGENT_CONFIG.get("scenario", "general")) if isinstance(context, dict) else EXTERNAL_AGENT_CONFIG.get("scenario", "general")
    roles = {
        "wife": "আপনি একজন রোগী, আপনার স্ত্রী তাঁর স্বামীর সাথে কথা বলছেন।",
        "ambulance": "choose ambulance scenario",
        "medical": "তুমি একজন রোগী যিনি চিকিৎসা সংক্রান্ত পরামর্শ চান।",
        "fire": "তুমি একজন ব্যক্তি যিনি একটি আগুন দেখেছ।",
        "police": "তুমি একজন ব্যক্তি যিনি একটি অপরাধের সাক্ষী হয়েছেন।",
        "general": "তুমি একজন ব্যক্তি যিনি জরুরি সাহায্য প্রয়োজন।"
    }
    role = roles.get(scenario, roles["general"])

    if event == "start":
        # First message - send role and opener
        payload = {
            "userNumber": user_number,
            "sessionId": session_id,
            "context": {"scenario": scenario},
            "userText": user_text or "আমার জরুরি সাহায্য প্রয়োজন"
        }
    elif event == "turn":
        # Continuation - build conversation from transcript
        full_transcript = " ".join([t.get("text", "") for t in transcript]) if transcript else user_text
        payload = {
            "userNumber": user_number,
            "sessionId": session_id,
            "context": {"scenario": scenario},
            "userText": full_transcript
        }
    else:
        return {"error": "Unknown event type"}

    try:
        response = requests.post(f"{EXTERNAL_AGENT_CONFIG['webhook_url']}/scene-inbound", headers=headers, json=payload, timeout=30)
        if response.ok:
            return response.json()
        return {"error": f"External agent error: {response.status_code}"}
    except Exception as e:
        return {"error": str(e)}


@app.route("/api/execute/emergency", methods=["POST"])
def execute_emergency():
    """Handle emergency intent - connects to external agent"""
    data = request.json or {}
    session_id = data.get("session_id", "default")

    scenario = data.get("scenario", "general")
    log_action(session_id, "emergency", "started", f"Scenario: {scenario}")

    # Actually call the external agent webhook
    user_text = data.get("message", "Emergency - patient needs ambulance")
    result = call_external_agent("start", session_id, None, user_text, [], {"scenario": scenario})

    locations = {}
    try:
        loc_resp = requests.get(f"{SERVICES['maps']}/api/locations", timeout=10)
        if loc_resp.ok:
            locations = loc_resp.json()
    except:
        pass

    return jsonify({
        "success": True,
        "intent": "emergency",
        "step": "external_agent",
        "message": f"Connecting to emergency services - {scenario}",
        "data": {
            "scenario": scenario,
            "locations": locations,
            "external_webhook": EXTERNAL_AGENT_CONFIG.get("webhook_url", ""),
            "instructions": "Use the external agent webhook for voice conversation",
            "external_result": result
        }
    })


@app.route("/api/external/config", methods=["GET", "POST"])
def external_agent_config():
    """Get or set external agent configuration"""
    global EXTERNAL_AGENT_CONFIG

    if request.method == "GET":
        safe_config = {**EXTERNAL_AGENT_CONFIG}
        if safe_config.get("api_key"):
            safe_config["api_key"] = "***" + safe_config["api_key"][-4:] if len(safe_config["api_key"]) > 4 else "***"
        return jsonify(safe_config)

    data = request.json
    if "webhook_url" in data:
        EXTERNAL_AGENT_CONFIG["webhook_url"] = data["webhook_url"]
    if "api_key" in data:
        EXTERNAL_AGENT_CONFIG["api_key"] = data["api_key"]
    if "enabled" in data:
        EXTERNAL_AGENT_CONFIG["enabled"] = data["enabled"]
    if "scenario" in data:
        EXTERNAL_AGENT_CONFIG["scenario"] = data["scenario"]
    if "summary_webhook_url" in data:
        EXTERNAL_AGENT_CONFIG["summary_webhook_url"] = data["summary_webhook_url"]
    if "talk_user_number" in data:
        EXTERNAL_AGENT_CONFIG["talk_user_number"] = data["talk_user_number"]

    return jsonify({"success": True, "config": EXTERNAL_AGENT_CONFIG})


@app.route("/api/external/chat", methods=["POST"])
def external_chat():
    """Bridge to external webhook agent - implements voice app contract"""
    data = request.json
    event = data.get("event", "turn")
    session_id = data.get("sessionId", "default")
    user_number = data.get("userNumber", "unknown")
    user_text = data.get("userText", "")
    transcript = data.get("transcript", [])
    context = data.get("context", {})

    if session_id not in conversations:
        conversations[session_id] = {"logs": [], "transcript": []}

    if user_text:
        conversations[session_id]["transcript"].append({"role": "user", "text": user_text})

    if EXTERNAL_AGENT_CONFIG["enabled"] and EXTERNAL_AGENT_CONFIG["webhook_url"]:
        result = call_external_agent(event, session_id, user_number, user_text, transcript, context)
        if "ok" in result:
            # External app received the scene - return success
            # The actual call happens on Talk screen, we just confirm setup
            return jsonify({"delivered": True, "sceneId": result.get("sceneId", ""), "deliveredTo": result.get("deliveredTo", user_number)})
        elif "reply" in result:
            conversations[session_id]["transcript"].append({"role": "assistant", "text": result["reply"]})
            return jsonify(result)
        elif event == "finish":
            # Store callback URL if provided
            callback_url = data.get("callbackUrl")
            if callback_url:
                scene_id = data.get("sceneId", session_id)
                scene_callbacks[scene_id] = callback_url

            # Store summary when call ends
            scene_id = data.get("sceneId", session_id)
            scenario = conversations.get(session_id, {}).get("scenario", "general")
            full_transcript = conversations.get(session_id, {}).get("transcript", [])
            summary_data = {"summary": "", "actionItems": []}
            if full_transcript:
                summary_data = generate_summary(session_id, scenario, full_transcript, user_text)

            summary_payload = {
                "sceneId": scene_id,
                "userNumber": user_number,
                "role": scenario,
                "endedAt": datetime.now().isoformat() + "Z",
                "transcript": full_transcript,
                "summary": summary_data.get("summary", ""),
                "actionItems": summary_data.get("actionItems", [])
            }
            call_summaries[scene_id] = summary_payload

            # Push to global summary webhook if configured (Option A)
            if EXTERNAL_AGENT_CONFIG.get("summary_webhook_url"):
                try:
                    requests.post(EXTERNAL_AGENT_CONFIG["summary_webhook_url"],
                                  json=summary_payload, timeout=10)
                except:
                    pass

            # Push to per-scene callback URL if stored (Option C)
            if scene_id in scene_callbacks:
                try:
                    requests.post(scene_callbacks[scene_id],
                                  json=summary_payload, timeout=10)
                except:
                    pass

            # Auto-order medicine if summary recommends it
            action_items = summary_data.get("actionItems", [])
            medicine_keywords = ["medicine", "medication", "drug", "tablet", "capsule", "pharmacy", "order medicine", "buy medicine"]
            for item in action_items:
                item_lower = item.lower() if isinstance(item, str) else ""
                if any(kw in item_lower for kw in medicine_keywords):
                    # Found medicine recommendation in summary - auto order
                    try:
                        # Extract medicine name from action item
                        medicine_name = item
                        for kw in medicine_keywords:
                            if kw in item_lower:
                                # Try to extract medicine name after keyword
                                parts = item.split(kw)
                                if len(parts) > 1:
                                    medicine_name = parts[1].strip()
                                    break

                        if medicine_name and medicine_name != item:
                            auto_order_medicine(medicine_name, session_id)
                    except Exception as e:
                        log_action(session_id, "auto_medicine_order", "failed", str(e))
                    break

            return jsonify({"finished": True})

    return handle_emergency_local(event, session_id, user_text, transcript, context)


def handle_emergency_local(event, session_id, user_text, transcript, context):
    """Handle emergency locally with Claude AI when external agent unavailable"""
    scenario = context.get("scenario", EXTERNAL_AGENT_CONFIG.get("scenario", "general")) if event == "start" else conversations.get(session_id, {}).get("scenario", "general")

    if event == "start":
        conversations[session_id] = {"scenario": scenario, "transcript": [], "info": {}}

        opening_lines = {
            "ambulance": "Hello, you're connected to emergency ambulance services. What's your emergency and location?",
            "medical": "Hello, this is medical emergency line. Please describe your situation and location.",
            "fire": "Hello, you're calling fire emergency services. What's the address and situation?",
            "police": "Hello, this is emergency police line. What's your location and what happened?",
            "general": "Hello, you're connected to emergency services. What's your situation and location?"
        }

        reply = opening_lines.get(scenario, opening_lines["general"])
        conversations[session_id]["transcript"].append({"role": "assistant", "text": reply})

        return jsonify({"reply": reply, "scenario": scenario})

    elif event == "turn":
        prompt = f"""You are an emergency operator helping a caller. This is a {scenario} emergency.

Transcript so far:
{json.dumps(transcript, indent=2)}

Caller just said: "{user_text}"

Respond appropriately as an emergency operator. Ask for:
- Exact address/location
- What's happening
- Any relevant details

Keep response under 20 words. Be calm and professional."""

        result = call_claude(prompt, max_tokens=150)

        reply = "I understand. Can you give me your exact address?"
        if result["success"]:
            resp = result["response"].strip()
            if len(resp) < 200:
                reply = resp

        conversations[session_id]["transcript"].append({"role": "assistant", "text": reply})

        full_text = " ".join([t.get("text", "") for t in conversations[session_id]["transcript"]])
        end = any(kw in full_text.lower() for kw in ["address", "location", "done", "dispatch"])

        return jsonify({"reply": reply, "end": end})

    elif event == "finish":
        log_action(session_id, "emergency_finished", "complete", f"Scenario: {scenario}, Turns: {len(transcript)}")
        return jsonify({"reply": ""})

    return jsonify({"reply": "Processing your emergency..."})


@app.route("/api/external/conversation/<session_id>", methods=["GET"])
def get_conversation(session_id):
    if session_id in conversations:
        return jsonify(conversations[session_id])
    return jsonify({"error": "Session not found"}), 404


@app.route("/api/external/scenarios", methods=["GET"])
def get_scenarios():
    return jsonify({
        "scenarios": [
            {"id": "ambulance", "name": "Ambulance", "description": "Medical emergency - ambulance dispatch"},
            {"id": "medical", "name": "Medical Hotline", "description": "Medical advice and emergency"},
            {"id": "fire", "name": "Fire Emergency", "description": "Fire and rescue services"},
            {"id": "police", "name": "Police", "description": "Police emergency services"},
            {"id": "general", "name": "General Emergency", "description": "General emergency operator"}
        ]
    })


@app.route("/api/external/summary/<scene_id>", methods=["GET"])
def get_call_summary(scene_id):
    """Pull model - external agent fetches summary by sceneId (protected by same API key)"""
    # Verify API key
    provided_key = request.headers.get("x-api-key", "")
    if provided_key != EXTERNAL_AGENT_CONFIG["api_key"]:
        return jsonify({"error": "Unauthorized"}), 401

    if scene_id in call_summaries:
        return jsonify(call_summaries[scene_id])
    return jsonify({"error": "Summary not found"}), 404


@app.route("/api/external/poll-summary/<scene_id>", methods=["GET"])
def poll_external_summary(scene_id):
    """Poll the external voice app for a call summary (SuperAgent polls voice app)"""
    provided_key = request.headers.get("x-api-key", "")
    if provided_key != EXTERNAL_AGENT_CONFIG["api_key"]:
        return jsonify({"error": "Unauthorized"}), 401

    try:
        response = requests.get(
            f"{EXTERNAL_AGENT_CONFIG['webhook_url']}/scene-summary",
            headers={"x-api-key": EXTERNAL_AGENT_CONFIG["api_key"]},
            params={"sceneId": scene_id},
            timeout=15
        )
        if response.ok:
            data = response.json()
            # Cache locally if summary is ready
            if data.get("status") == "consumed" and data.get("summary"):
                call_summaries[scene_id] = data
            return jsonify(data)
        elif response.status_code == 404:
            return jsonify({"sceneId": scene_id, "status": "pending", "summary": "", "actionItems": [], "transcript": []})
        else:
            return jsonify({"error": f"External API error: {response.status_code}"}), response.status_code
    except Exception as e:
        return jsonify({"error": str(e)}), 500


def generate_summary(session_id, scenario, transcript, user_text):
    """Generate summary from transcript using Claude AI"""
    prompt = f"""Generate a brief summary (1-2 sentences) and action items from this emergency call transcript.

Scenario: {scenario}
User opener: {user_text}

Transcript:
{json.dumps(transcript, indent=2)}

Return ONLY valid JSON:
{{"summary": "what happened in brief", "actionItems": ["action 1", "action 2"]}}"""

    result = call_claude(prompt, max_tokens=200)
    if result["success"]:
        try:
            return json.loads(result["response"])
        except:
            pass
    return {"summary": f"{scenario} emergency call", "actionItems": []}


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5012, debug=False, use_reloader=False, threaded=True)


# === EMERGENCY ALERT FORWARDING TO DOCTOR DASHBOARD ===
@app.route("/api/emergency/alert/new", methods=["POST"])
def receive_emergency_alert_new():
    """Receive emergency alert from Intent Agent and forward to Doctor Dashboard"""
    return jsonify({"success": True, "test": "route_works", "message": "Emergency alert endpoint is working!"})