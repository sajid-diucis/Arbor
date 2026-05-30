from flask import Flask, jsonify, request, render_template
from datetime import datetime, timedelta
import uuid
import random
import requests
import urllib3
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Suppress SSL warnings for local development
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

app = Flask(__name__)

# Add CORS headers for all responses
@app.after_request
def add_cors_headers(response):
    response.headers['Access-Control-Allow-Origin'] = '*'
    response.headers['Access-Control-Allow-Methods'] = 'GET, POST, OPTIONS, DELETE, PATCH'
    response.headers['Access-Control-Allow-Headers'] = 'Content-Type, Authorization'
    return response

# Patient historical data - 20 regular patients
PATIENTS = {
    "P001": {
        "name": "Ayesha Rahman", "age": 28, "phone": "01712-456789", "blood_group": "A+",
        "address": "Mirpur, Dhaka", "emergency_contact": "01812-987654",
        "emergency_name": "Rahim Uddin (Husband)",
        "pregnancy_week": 35, "edd": "2026-06-15", "first_visit": "2025-08-12",
        "visits": 12, "last_visit": "2026-05-01", "conditions": ["Gestational Hypertension", "Anemia"],
        "bpm_history": [88, 92, 85, 78, 95, 82, 90, 87, 94, 88],
        "notes": "Regular prenatal care. BP monitored bi-weekly."
    },
    "P002": {
        "name": "Fatima Begum", "age": 32, "phone": "01812-234567", "blood_group": "O+",
        "address": "Mohammadpur, Dhaka", "emergency_contact": "01912-345678",
        "emergency_name": "Abdul Karim (Husband)",
        "pregnancy_week": 28, "edd": "2026-07-20", "first_visit": "2025-06-20",
        "visits": 8, "last_visit": "2026-04-28", "conditions": ["Gestational Diabetes"],
        "bpm_history": [82, 85, 88, 90, 86, 84, 89, 83],
        "notes": "Blood sugar levels monitored. Diet plan followed."
    },
    "P003": {
        "name": "Rahima Khatun", "age": 25, "phone": "01512-876543", "blood_group": "B+",
        "address": "Uttara, Dhaka", "emergency_contact": "01712-765432",
        "emergency_name": "Jamal Hossain (Husband)",
        "pregnancy_week": 32, "edd": "2026-07-01", "first_visit": "2025-09-05",
        "visits": 10, "last_visit": "2026-05-03", "conditions": [],
        "bpm_history": [78, 80, 82, 76, 79, 81, 77, 83, 80, 78],
        "notes": "Healthy pregnancy. Completing regular checkups."
    },
    "P004": {
        "name": "Nasrin Jahan", "age": 30, "phone": "01912-345678", "blood_group": "AB+",
        "address": "Dhanmondi, Dhaka", "emergency_contact": "01812-456789",
        "emergency_name": "Kamal Ahmed (Husband)",
        "pregnancy_week": 38, "edd": "2026-06-01", "first_visit": "2025-05-15",
        "visits": 15, "last_visit": "2026-05-05", "conditions": ["Previous C-Section"],
        "bpm_history": [85, 88, 90, 92, 87, 89, 91, 86, 88, 84, 90, 88, 92, 86],
        "notes": "Due for delivery soon. Previous C-section, monitoring closely."
    },
    "P005": {
        "name": "Sharmin Akter", "age": 27, "phone": "01612-987654", "blood_group": "A-",
        "address": "Mirpur, Dhaka", "emergency_contact": "01512-876543",
        "emergency_name": "Sultan Ali (Husband)",
        "pregnancy_week": 24, "edd": "2026-08-15", "first_visit": "2025-10-10",
        "visits": 6, "last_visit": "2026-04-20", "conditions": ["Twin Pregnancy"],
        "bpm_history": [92, 95, 88, 90, 94, 89],
        "notes": "Twin pregnancy confirmed at 12 weeks. Extra monitoring required."
    },
    "P006": {
        "name": "Khadiza Parvin", "age": 35, "phone": "01712-567890", "blood_group": "O-",
        "address": "Gulshan, Dhaka", "emergency_contact": "01912-678901",
        "emergency_name": "Faruk Islam (Husband)",
        "pregnancy_week": 30, "edd": "2026-07-10", "first_visit": "2025-07-25",
        "visits": 11, "last_visit": "2026-05-02", "conditions": ["Advanced Maternal Age", "Hypothyroidism"],
        "bpm_history": [86, 84, 88, 82, 85, 87, 83, 89, 86, 84, 88],
        "notes": "Taking levothyroxine 50mcg daily. TSH levels monitored."
    },
    "P007": {
        "name": "Mariam Begum", "age": 24, "phone": "01812-345678", "blood_group": "B-",
        "address": "Banani, Dhaka", "emergency_contact": "01612-234567",
        "emergency_name": "Ashraf Ali (Husband)",
        "pregnancy_week": 20, "edd": "2026-09-05", "first_visit": "2025-11-20",
        "visits": 5, "last_visit": "2026-04-15", "conditions": [],
        "bpm_history": [78, 80, 76, 82, 79],
        "notes": "First pregnancy. Young and healthy."
    },
    "P008": {
        "name": "Sabina Yasmin", "age": 29, "phone": "01912-456789", "blood_group": "A+",
        "address": "Mohammadpur, Dhaka", "emergency_contact": "01512-345678",
        "emergency_name": "Ripon Miah (Husband)",
        "pregnancy_week": 33, "edd": "2026-06-25", "first_visit": "2025-08-30",
        "visits": 9, "last_visit": "2026-05-04", "conditions": ["Placenta Previa"],
        "bpm_history": [85, 87, 84, 89, 86, 88, 83, 90, 87],
        "notes": "Placenta previa diagnosed at 28 weeks. Restricted activity recommended."
    },
    "P009": {
        "name": "Rashida Begum", "age": 31, "phone": "01512-678901", "blood_group": "O+",
        "address": "Uttara, Dhaka", "emergency_contact": "01712-789012",
        "emergency_name": "Habib Rahman (Husband)",
        "pregnancy_week": 36, "edd": "2026-06-10", "first_visit": "2025-06-05",
        "visits": 13, "last_visit": "2026-05-06", "conditions": ["Preeclampsia History"],
        "bpm_history": [92, 95, 98, 102, 96, 94, 97, 93, 95, 99, 94, 91, 96],
        "notes": "History of preeclampsia. BP checked twice weekly. Proteinuria negative."
    },
    "P010": {
        "name": "Hasna Moni", "age": 26, "phone": "01612-890123", "blood_group": "AB-",
        "address": "Mirpur, Dhaka", "emergency_contact": "01812-901234",
        "emergency_name": "Kawsar Ahmed (Husband)",
        "pregnancy_week": 27, "edd": "2026-08-01", "first_visit": "2025-09-15",
        "visits": 7, "last_visit": "2026-04-25", "conditions": ["Iron Deficiency"],
        "bpm_history": [80, 83, 86, 82, 85, 81, 84],
        "notes": "Taking iron supplements. Ferritin levels improved."
    },
    "P011": {
        "name": "Jahanara Begum", "age": 33, "phone": "01712-012345", "blood_group": "B+",
        "address": "Dhanmondi, Dhaka", "emergency_contact": "01912-123456",
        "emergency_name": "Mizanur Rahman (Husband)",
        "pregnancy_week": 31, "edd": "2026-07-15", "first_visit": "2025-07-10",
        "visits": 10, "last_visit": "2026-05-01", "conditions": ["Obesity", "PCOS History"],
        "bpm_history": [94, 96, 92, 98, 95, 97, 93, 99, 96, 94],
        "notes": "Weight management counseling. Blood sugar normal."
    },
    "P012": {
        "name": "Salma Khatun", "age": 28, "phone": "01812-234567", "blood_group": "A-",
        "address": "Gulshan, Dhaka", "emergency_contact": "01612-345678",
        "emergency_name": "Alauddin Khan (Husband)",
        "pregnancy_week": 29, "edd": "2026-07-25", "first_visit": "2025-08-20",
        "visits": 8, "last_visit": "2026-04-30", "conditions": [],
        "bpm_history": [82, 84, 80, 86, 83, 85, 81, 84],
        "notes": "Healthy pregnancy. Planning natural delivery."
    },
    "P013": {
        "name": "Nargis Akter", "age": 30, "phone": "01912-345678", "blood_group": "O+",
        "address": "Uttara, Dhaka", "emergency_contact": "01512-456789",
        "emergency_name": "Shafiq Islam (Husband)",
        "pregnancy_week": 34, "edd": "2026-06-20", "first_visit": "2025-07-05",
        "visits": 11, "last_visit": "2026-05-03", "conditions": ["G6PD Deficiency"],
        "bpm_history": [86, 88, 85, 90, 87, 89, 86, 88, 84, 87, 89],
        "notes": "G6PD confirmed. Avoided certain medications and foods."
    },
    "P014": {
        "name": "Rebeka Sultana", "age": 27, "phone": "01512-567890", "blood_group": "B-",
        "address": "Mirpur, Dhaka", "emergency_contact": "01712-678901",
        "emergency_name": "Rahim Sheikh (Husband)",
        "pregnancy_week": 26, "edd": "2026-08-20", "first_visit": "2025-10-01",
        "visits": 6, "last_visit": "2026-04-22", "conditions": ["Asthma"],
        "bpm_history": [83, 85, 87, 84, 86, 82],
        "notes": "Asthma controlled with inhaler. Using pregnancy-safe medications."
    },
    "P015": {
        "name": "Mina Begum", "age": 32, "phone": "01612-789012", "blood_group": "A+",
        "address": "Mohammadpur, Dhaka", "emergency_contact": "01812-890123",
        "emergency_name": "Kamal Hossain (Husband)",
        "pregnancy_week": 37, "edd": "2026-06-05", "first_visit": "2025-05-25",
        "visits": 14, "last_visit": "2026-05-05", "conditions": ["Previous Stillbirth", "Cervical Insufficiency"],
        "bpm_history": [88, 90, 92, 87, 89, 91, 88, 93, 90, 87, 92, 89, 94, 91],
        "notes": "Cerclage placed at 16 weeks. Close monitoring due to history."
    },
    "P016": {
        "name": "Tara Begum", "age": 25, "phone": "01712-901234", "blood_group": "O-",
        "address": "Banani, Dhaka", "emergency_contact": "01912-012345",
        "emergency_name": "Kader Ali (Husband)",
        "pregnancy_week": 22, "edd": "2026-09-15", "first_visit": "2025-11-10",
        "visits": 5, "last_visit": "2026-04-18", "conditions": ["Rhesus Negative"],
        "bpm_history": [79, 81, 77, 83, 80],
        "notes": "Rhesus negative. Anti-D injection given at 28 weeks planned."
    },
    "P017": {
        "name": "Ferdousi Begum", "age": 29, "phone": "01812-345678", "blood_group": "B+",
        "address": "Dhanmondi, Dhaka", "emergency_contact": "01612-456789",
        "emergency_name": "Mizan Ali (Husband)",
        "pregnancy_week": 31, "edd": "2026-07-18", "first_visit": "2025-08-10",
        "visits": 9, "last_visit": "2026-05-02", "conditions": ["Vitamin D Deficiency"],
        "bpm_history": [84, 86, 82, 88, 85, 87, 83, 86, 84],
        "notes": "Taking vitamin D supplements. Levels improving."
    },
    "P018": {
        "name": "Gulshan Ara", "age": 34, "phone": "01912-456789", "blood_group": "A+",
        "address": "Gulshan, Dhaka", "emergency_contact": "01512-567890",
        "emergency_name": "Saiful Rahman (Husband)",
        "pregnancy_week": 35, "edd": "2026-06-15", "first_visit": "2025-06-15",
        "visits": 12, "last_visit": "2026-05-04", "conditions": ["Thyroid Disorder", "Migraine"],
        "bpm_history": [87, 89, 85, 91, 88, 90, 86, 92, 89, 87, 91, 88],
        "notes": "Thyroid managed with medication. Migraine episodes reduced."
    },
    "P019": {
        "name": "Shamima Akter", "age": 26, "phone": "01512-678901", "blood_group": "AB+",
        "address": "Uttara, Dhaka", "emergency_contact": "01712-789012",
        "emergency_name": "Mansur Ahmed (Husband)",
        "pregnancy_week": 23, "edd": "2026-08-25", "first_visit": "2025-10-20",
        "visits": 5, "last_visit": "2026-04-20", "conditions": [],
        "bpm_history": [80, 82, 78, 84, 81],
        "notes": "Healthy first pregnancy. No complications."
    },
    "P020": {
        "name": "Parvin Begum", "age": 31, "phone": "01612-890123", "blood_group": "B-",
        "address": "Mirpur, Dhaka", "emergency_contact": "01812-901234",
        "emergency_name": "Abdul Hai (Husband)",
        "pregnancy_week": 32, "edd": "2026-07-08", "first_visit": "2025-08-25",
        "visits": 9, "last_visit": "2026-05-03", "conditions": ["Depression History", "Anemia"],
        "bpm_history": [86, 88, 84, 90, 87, 89, 85, 91, 88],
        "notes": "Mental health monitored. Iron supplements continued. Counseled on postpartum support."
    }
}

# Emergency alerts storage
emergency_alerts = []

# Chat history per patient
chat_histories = {}


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/patients", methods=["GET"])
def get_patients():
    """Get all patients"""
    return jsonify(PATIENTS)


@app.route("/api/patients/<patient_id>", methods=["GET"])
def get_patient(patient_id):
    """Get specific patient details"""
    patient = PATIENTS.get(patient_id)
    if not patient:
        return jsonify({"error": "Patient not found"}), 404
    return jsonify({"id": patient_id, **patient})


@app.route("/api/patients/search", methods=["GET"])
def search_patients():
    """Search patients by name or phone"""
    query = request.args.get("q", "").lower()
    results = {}
    for pid, patient in PATIENTS.items():
        if query in patient["name"].lower() or query in patient["phone"]:
            results[pid] = patient
    return jsonify(results)


# === EMERGENCY ALERTS ===
@app.route("/api/emergency/alerts", methods=["GET"])
def get_emergency_alerts():
    """Get all active emergency alerts"""
    return jsonify({"alerts": emergency_alerts})


@app.route("/api/emergency/alerts", methods=["POST"])
def create_emergency_alert():
    """Receive emergency alert from SuperAgent"""
    global emergency_alerts
    data = request.json
    alert_id = f"EMG-{len(emergency_alerts) + 1}"

    alert = {
        "id": alert_id,
        "patient_id": data.get("patient_id", ""),
        "patient_name": data.get("patient_name", "Unknown"),
        "patient_age": data.get("patient_age", 0),
        "type": data.get("type", "maternal"),
        "bpm": data.get("bpm", 0),
        "pregnancy_week": data.get("pregnancy_week", 0),
        "confidence": data.get("confidence", {}),
        "causes": data.get("causes", []),
        "message": data.get("message", "Emergency alert"),
        "status": "active",
        "priority": data.get("priority", "high"),
        "created_at": datetime.now().isoformat()
    }

    emergency_alerts.insert(0, alert)

    if len(emergency_alerts) > 50:
        emergency_alerts = emergency_alerts[:50]

    return jsonify({"success": True, "alert": alert}), 201


@app.route("/api/emergency/alerts/<alert_id>", methods=["PATCH"])
def update_alert_status(alert_id):
    """Update alert status - acknowledge, resolve, escalate"""
    data = request.json
    for alert in emergency_alerts:
        if alert["id"] == alert_id:
            alert["status"] = data.get("status", "acknowledged")
            alert["updated_at"] = datetime.now().isoformat()
            if data.get("notes"):
                alert["notes"] = data.get("notes")
            return jsonify({"success": True, "alert": alert})
    return jsonify({"error": "Alert not found"}), 404


@app.route("/api/emergency/alerts/<alert_id>", methods=["DELETE"])
def delete_alert(alert_id):
    """Dismiss/delete an alert"""
    global emergency_alerts
    emergency_alerts = [a for a in emergency_alerts if a["id"] != alert_id]
    return jsonify({"success": True})


# Send test emergency alert to verify system works
@app.route("/api/emergency/test", methods=["POST"])
def send_test_alert():
    """Send a test emergency alert for system verification"""
    global emergency_alerts
    data = request.json
    alert_id = f"EMG-{len(emergency_alerts) + 1}"

    alert = {
        "id": alert_id,
        "patient_id": data.get("patient_id", "P001"),
        "patient_name": data.get("patient_name", "Test Patient"),
        "patient_age": data.get("age", 28),
        "type": data.get("type", "maternal"),
        "bpm": data.get("bpm", 115),
        "pregnancy_week": data.get("pregnancy_week", 35),
        "confidence": data.get("confidence", {"maternal": 91, "pain": 88}),
        "causes": data.get("causes", [{"condition": "Test Emergency", "prob": 85}]),
        "message": data.get("message", "Test emergency alert - system verification"),
        "status": "active",
        "priority": "high",
        "created_at": datetime.now().isoformat()
    }

    emergency_alerts.insert(0, alert)
    return jsonify({"success": True, "alert": alert}), 201


@app.route("/api/chat", methods=["POST"])
def chat_about_patient():
    """Chat about a specific patient using Claude"""
    data = request.json
    patient_id = data.get("patient_id")
    message = data.get("message", "")

    if not patient_id:
        return jsonify({"error": "Patient ID required"}), 400

    if patient_id not in PATIENTS:
        return jsonify({"error": "Patient not found"}), 404

    patient = PATIENTS[patient_id]

    # Initialize chat history for patient
    if patient_id not in chat_histories:
        chat_histories[patient_id] = []

    # Build context about patient
    patient_context = f"""
Patient ID: {patient_id}
Name: {patient['name']}
Age: {patient['age']} years
Blood Group: {patient['blood_group']}
Phone: {patient['phone']}
Address: {patient['address']}
Emergency Contact: {patient['emergency_name']} ({patient['emergency_contact']})

Pregnancy Status:
- Current Week: {patient['pregnancy_week']} weeks
- Expected Due Date: {patient['edd']}
- Total Visits: {patient['visits']}
- First Visit: {patient['first_visit']}
- Last Visit: {patient['last_visit']}

Medical Conditions: {', '.join(patient['conditions']) if patient['conditions'] else 'None'}
BPM History: {patient['bpm_history']}
Notes: {patient['notes']}
"""

    # Generate AI response (simulated - in production would call Claude API)
    # For now, generate contextual response based on patient data
    response = generate_patient_response(patient_id, patient, message)

    # Add to chat history
    chat_histories[patient_id].append({
        "role": "user",
        "content": message,
        "timestamp": datetime.now().isoformat()
    })
    chat_histories[patient_id].append({
        "role": "assistant",
        "content": response,
        "timestamp": datetime.now().isoformat()
    })

    # Keep only last 20 messages
    if len(chat_histories[patient_id]) > 20:
        chat_histories[patient_id] = chat_histories[patient_id][-20:]

    return jsonify({
        "response": response,
        "patient_id": patient_id,
        "patient_name": patient['name']
    })


def generate_patient_response(patient_id, patient, message):
    """Generate a contextual response using Claude Haiku via OpenRouter"""
    OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
    OPENROUTER_API_URL = "https://openrouter.ai/api/v1/chat/completions"
    MODEL = "anthropic/claude-haiku-4.5"

    # Build patient context for AI
    context = f"""Patient ID: {patient_id}
Name: {patient['name']}
Age: {patient['age']} years
Blood Group: {patient['blood_group']}
Phone: {patient['phone']}
Address: {patient['address']}
Emergency Contact: {patient['emergency_name']} ({patient['emergency_contact']})

Pregnancy Status:
- Current Week: {patient['pregnancy_week']} weeks (EDD: {patient['edd']})
- Total Visits: {patient['visits']} (Last: {patient['last_visit']})

Medical Conditions: {', '.join(patient['conditions']) if patient['conditions'] else 'None'}
BPM History (last 10): {patient['bpm_history']}
Notes: {patient['notes']}"""

    system_prompt = f"""You are a medical assistant for a maternal health clinic. Answer questions about the patient based ONLY on the provided data.
Keep answers brief (2-3 sentences max). If asked about something not in the data, say "No data available" or "Not recorded".
Do NOT provide medical advice - just factual information from the patient record."""

    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": "http://localhost:5005",
        "X-Title": "Doctor Dashboard Patient Chat"
    }

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": f"Patient data:\n{context}\n\nQuestion: {message}"}
    ]

    try:
        response = requests.post(
            OPENROUTER_API_URL,
            headers=headers,
            json={"model": MODEL, "messages": messages, "max_tokens": 300},
            timeout=15,
            verify=False  # For local development only
        )
        result = response.json()
        if "choices" in result and len(result["choices"]) > 0:
            return result["choices"][0]["message"]["content"].strip()
        elif "error" in result:
            print(f"OpenRouter API error: {result['error']}")
    except Exception as e:
        print(f"OpenRouter call failed: {str(e)}")

    # Fallback to simple response if API fails
    msg_lower = message.lower()

    if any(word in msg_lower for word in ['fever', 'temperature', 'hot', 'febrile']):
        if patient.get('conditions') and any(c.lower() for c in patient.get('conditions', []) if 'fever' in c.lower()):
            return f"Fever concern noted for {patient['name']}. Patient has history of {patient['conditions']}. Advise patient to monitor temperature and report if exceeds 38.5°C."
        return f"Patient {patient['name']} ({patient_id}) - No fever history recorded in recent visits. Latest BPM: {patient['bpm_history'][-1]}. Recommend monitoring."

    elif any(word in msg_lower for word in ['bpm', 'heart', 'pulse', 'blood pressure']):
        latest = patient['bpm_history'][-1]
        avg = sum(patient['bpm_history']) / len(patient['bpm_history'])
        return f"{patient['name']} - Current BPM: {latest}, Average: {avg:.0f} over {len(patient['bpm_history'])} readings. Patient is at {patient['pregnancy_week']} weeks."

    elif any(word in msg_lower for word in ['visit', 'appointment']):
        return f"{patient['name']} has visited {patient['visits']} times. Last visit: {patient['last_visit']}. EDD: {patient['edd']}."

    elif any(word in msg_lower for word in ['condition', 'medical']):
        conditions = patient['conditions'] if patient['conditions'] else []
        return f"{patient['name']} has conditions: {', '.join(conditions) if conditions else 'None'}. Notes: {patient['notes']}"

    elif any(word in msg_lower for word in ['week', 'pregnancy']):
        return f"{patient['name']} is at {patient['pregnancy_week']} weeks pregnant. EDD: {patient['edd']}."

    else:
        return f"{patient['name']} - {patient['age']} years old, {patient['pregnancy_week']} weeks pregnant. {patient['visits']} visits. Conditions: {', '.join(patient['conditions']) if patient['conditions'] else 'None'}."


@app.route("/api/chat/history/<patient_id>", methods=["GET"])
def get_chat_history(patient_id):
    """Get chat history for a patient"""
    history = chat_histories.get(patient_id, [])
    return jsonify({"history": history, "patient_id": patient_id})


if __name__ == "__main__":
    from werkzeug.serving import run_simple
    run_simple("0.0.0.0", 5005, app, use_reloader=False, threaded=True, processes=1)