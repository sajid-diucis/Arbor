from flask import Flask, jsonify, request, render_template
from datetime import datetime, timedelta
import uuid
import random

app = Flask(__name__)

patients = {}
chat_histories = {}
EXTERNAL_AGENT_URL = "http://localhost:11434/api/chat"


def generate_mock_patients():
    names = [
        "Fatima Begum", "Rahima Khatun", "Amina Bewa", "Sharmin Akter",
        "Nasrin Jahan", "Rashida Begum", "Sultana Razia", "Khadiza Parvin",
        "Mariam Akter", "Hasina Begum"
    ]
    locations = ["Dhaka", "Chittagong", "Sylhet", "Rajshahi", "Khulna", "Barisal", "Rangpur"]

    base_date = datetime(2026, 5, 4)

    patients_data = [
        {
            "id": str(uuid.uuid4())[:8],
            "name": names[i],
            "age": random.randint(18, 38),
            "location": random.choice(locations),
            "trimester": 3,
            "edd": (base_date + timedelta(days=random.randint(14, 90))).strftime("%Y-%m-%d"),
            "status": random.choice(["high-risk", "moderate", "stable"]),
            "lastVisit": (base_date - timedelta(days=random.randint(1, 14))).strftime("%Y-%m-%d"),
            "visits": random.randint(2, 8),
            "demo": {
                "ageRisk": random.choice([False, True, False]),
                "obHistory": random.choice(["None", "Previous C-section", "Stillbirth", "Miscarriage"]),
                "chronic": random.choice(["None", "HTN", "Diabetes", "Thyroid"]),
                "bloodGroup": random.choice(["A+", "B+", "O+", "AB+", "A-", "B-"]),
                "rhNegative": random.choice([False, True, False]),
                "bmi": round(random.uniform(18, 32), 1),
                "distance": random.randint(1, 25)
            },
            "vitals": {
                "bp": {"systolic": random.randint(100, 160), "diastolic": random.randint(60, 100), "trend": random.choice(["↑", "↓", "→", "⚠"])},
                "hb": round(random.uniform(8.0, 13.5), 1),
                "hbTrend": random.choice(["↓", "↓", "→", "↑"]),
                "weight": round(random.uniform(45, 85), 1),
                "weightTrend": random.choice(["↑", "↓", "→"]),
                "edema": random.choice([True, False]),
                "fever": random.choice([True, False]),
                "headache": random.choice([True, False]),
                "vision": random.choice([True, False])
            },
            "fetal": {
                "fundalHeight": random.randint(24, 38),
                "growthTrend": random.choice(["Normal", "IUGR", "Macrosomia"]),
                "movement": random.choice(["Normal", "Reduced", "Absent"]),
                "position": random.choice(["Cephalic", "Breech", "Transverse"])
            },
            "lab": {
                "hb": round(random.uniform(8.0, 13.5), 1),
                "glucose": round(random.uniform(70, 140), 1),
                "gdms": random.choice(["Normal", "GDM"]),
                "urine": random.choice(["Normal", "Protein+", "Protein++", "UTI"])
            },
            "nutrition": {
                "dietScore": random.randint(3, 10),
                "ironAdherence": random.choice(["Good", "Partial", "Poor"]),
                "foodInsecurity": random.choice([False, True])
            },
            "access": {
                "distance": random.randint(1, 25),
                "transportTime": random.randint(15, 120),
                "previousHomeBirth": random.choice([True, False])
            },
            "postpartum": {
                "bleeding": random.choice(["Normal", "Heavy", "Excessive"]),
                "lochia": random.choice(["Normal", "Light", "Heavy"]),
                "mood": random.choice(["Normal", "Withdrawn", "Anxious", "PMDD"]),
                "bp": {"systolic": random.randint(100, 140), "diastolic": random.randint(60, 90)},
                "lactation": random.choice(["Good", "Poor", "Not established"])
            },
            "newborn": {
                "birthWeight": round(random.uniform(2.0, 4.0), 2),
                "temp": round(random.uniform(36.0, 37.5), 1),
                "feeding": random.choice(["Good", "Poor", "Not feeding"]),
                "cry": random.choice(["Normal", "Weak", "Absent"])
            },
            "risks": [],
            "causalChains": [],
            "lastHbDate": (base_date - timedelta(days=random.randint(7, 42))).strftime("%Y-%m-%d"),
            "confidence": {}
        }
        for i in range(10)
    ]

    # Calculate risks and causal chains for each patient
    for p in patients_data:
        p["risks"], p["causalChains"] = calculate_risks(p)

        # Set confidence based on recency
        days_since_hb = (base_date - datetime.strptime(p["lastHbDate"], "%Y-%m-%d")).days
        p["confidence"] = {
            "hb": "LOW" if days_since_hb > 28 else ("MEDIUM" if days_since_hb > 14 else "HIGH"),
            "bp": "HIGH",
            "fetal": "MEDIUM",
            "diet": "LOW"
        }

    return patients_data


def calculate_risks(patient):
    risks = []
    chains = []

    # Anemia risk
    if patient["vitals"]["hb"] < 10:
        risks.append({
            "level": "HIGH",
            "condition": "Maternal Anemia",
            "cause": f"Low Hb ({patient['vitals']['hb']}) + {patient['nutrition']['ironAdherence'].lower()} iron adherence",
            "evidence": [f"Hb: {patient['vitals']['hb']}", f"Iron: {patient['nutrition']['ironAdherence']}"],
            "futureRisk": "Fetal growth restriction, low birth weight",
            "action": "Immediate iron supplementation, dietary counseling"
        })
        chains.append({
            "name": "Anemia Cascade",
            "steps": ["Low dietary iron", f"Low Hb ({patient['vitals']['hb']})", "Reduced oxygen delivery",
                      "Placental insufficiency", f"Fetal growth restriction → {patient['fetal']['growthTrend']}"]
        })

    # Hypertension / Preeclampsia risk
    if patient["vitals"]["bp"]["systolic"] >= 140 or patient["vitals"]["bp"]["trend"] == "↑":
        severity = "CRITICAL" if patient["vitals"]["bp"]["systolic"] >= 150 else "HIGH"
        risks.append({
            "level": severity,
            "condition": "Preeclampsia",
            "cause": "Rising BP trend + symptoms",
            "evidence": [f"BP: {patient['vitals']['bp']['systolic']}/{patient['vitals']['bp']['diastolic']} ({patient['vitals']['bp']['trend']})",
                         f"Headache: {'Yes' if patient['vitals']['headache'] else 'No'}",
                         f"Edema: {'Yes' if patient['vitals']['edema'] else 'No'}"],
            "futureRisk": "Eclampsia, organ failure, fetal distress",
            "action": "Urgent referral within 24h, start antihypertensive protocol"
        })
        chains.append({
            "name": "Preeclampsia Chain",
            "steps": ["Abnormal placental development", "Rising BP",
                      f"BP spike to {patient['vitals']['bp']['systolic']}/{patient['vitals']['bp']['diastolic']}",
                      "Endothelial damage", "Seizure risk (Eclampsia)"]
        })

    # GDM risk
    if patient["lab"]["gdms"] == "GDM":
        risks.append({
            "level": "HIGH",
            "condition": "Gestational Diabetes",
            "cause": "Glucose intolerance detected",
            "evidence": [f"Glucose: {patient['lab']['glucose']}", "GDM screening: Positive"],
            "futureRisk": "Macrosomia, obstructed labor",
            "action": "Glucose management, dietary modification, possible insulin"
        })
        chains.append({
            "name": "GDM Pathway",
            "steps": ["Maternal glucose intolerance", f"High glucose ({patient['lab']['glucose']})",
                      "Macrosomia risk", "Obstructed labor / C-section"]
        })

    # Access risk
    if patient["access"]["distance"] > 10:
        risks.append({
            "level": "HIGH",
            "condition": "Access Delay Risk",
            "cause": "Distance to facility > 10km",
            "evidence": [f"Distance: {patient['access']['distance']}km", f"Transport time: {patient['access']['transportTime']}min"],
            "futureRisk": "Delayed emergency care, increased mortality",
            "action": "Pre-arrange emergency transport, community health worker alert"
        })
        chains.append({
            "name": "Access Delay Chain",
            "steps": [f"Rural location ({patient['access']['distance']}km)", "Transport delay",
                      "Untreated complications", "Maternal mortality risk"]
        })

    # Previous C-section risk
    if patient["demo"]["obHistory"] == "Previous C-section":
        risks.append({
            "level": "MEDIUM",
            "condition": "Previous C-section",
            "cause": "Prior surgical delivery",
            "evidence": ["OB History: Previous C-section"],
            "futureRisk": "Uterine rupture risk, repeat C-section needed",
            "action": "Plan repeat C-section at 38-39 weeks, monitor closely"
        })

    # Postpartum specific risks
    if patient.get("postpartum"):
        if patient["postpartum"]["bleeding"] == "Heavy" or patient["postpartum"]["lochia"] == "Heavy":
            risks.append({
                "level": "CRITICAL",
                "condition": "Postpartum Hemorrhage",
                "cause": "Excessive bleeding post-delivery",
                "evidence": [f"Bleeding: {patient['postpartum']['bleeding']}", f"Lochia: {patient['postpartum']['lochia']}"],
                "futureRisk": "Hemorrhagic shock, mortality",
                "action": "Immediate medical intervention, transfusion preparation"
            })

        if patient["postpartum"]["mood"] in ["Withdrawn", "Anxious", "PMDD"]:
            risks.append({
                "level": "HIGH",
                "condition": "Postpartum Depression Risk",
                "cause": "Mood disturbance detected",
                "evidence": [f"Mood: {patient['postpartum']['mood']}"],
                "futureRisk": "Maternal depression, poor newborn care",
                "action": "Psychological support, monitor closely"
            })

    if not risks:
        risks.append({
            "level": "LOW",
            "condition": "Stable",
            "cause": "No significant risk factors detected",
            "evidence": ["All parameters within normal range"],
            "futureRisk": "Minimal",
            "action": "Continue routine monitoring"
        })

    return risks, chains


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/patient/<patient_id>")
def patient_detail(patient_id):
    return render_template("patient.html", patient_id=patient_id)


@app.route("/api/patients", methods=["GET"])
def get_patients():
    return jsonify(list(patients.values()))


@app.route("/api/patients", methods=["POST"])
def add_patient():
    data = request.json
    patient_id = data.get("id", str(uuid.uuid4())[:8])
    data["id"] = patient_id

    if "demo" not in data:
        data["demo"] = {"ageRisk": False, "obHistory": "None", "chronic": "None", "bloodGroup": "A+", "rhNegative": False, "bmi": 22, "distance": 5}
    if "vitals" not in data:
        data["vitals"] = {"bp": {"systolic": 120, "diastolic": 80, "trend": "→"}, "hb": 12, "hbTrend": "→", "weight": 60, "weightTrend": "→", "edema": False, "fever": False, "headache": False, "vision": False}
    if "fetal" not in data:
        data["fetal"] = {"fundalHeight": 30, "growthTrend": "Normal", "movement": "Normal", "position": "Cephalic"}
    if "lab" not in data:
        data["lab"] = {"hb": 12, "glucose": 100, "gdms": "Normal", "urine": "Normal"}
    if "nutrition" not in data:
        data["nutrition"] = {"dietScore": 7, "ironAdherence": "Good", "foodInsecurity": False}
    if "access" not in data:
        data["access"] = {"distance": 5, "transportTime": 30, "previousHomeBirth": False}
    if "postpartum" not in data:
        data["postpartum"] = {"bleeding": "Normal", "lochia": "Normal", "mood": "Normal", "bp": {"systolic": 120, "diastolic": 80}, "lactation": "Good"}
    if "newborn" not in data:
        data["newborn"] = {"birthWeight": 3.0, "temp": 37.0, "feeding": "Good", "cry": "Normal"}

    data["risks"], data["causalChains"] = calculate_risks(data)

    patients[patient_id] = data
    return jsonify({"success": True, "patient": data}), 201


@app.route("/api/patients/<patient_id>", methods=["GET"])
def get_patient(patient_id):
    patient = patients.get(patient_id)
    if not patient:
        return jsonify({"error": "Patient not found"}), 404
    return jsonify(patient)


@app.route("/api/patients/<patient_id>", methods=["PUT", "PATCH"])
def update_patient(patient_id):
    if patient_id not in patients:
        return jsonify({"error": "Patient not found"}), 404
    data = request.json
    patients[patient_id].update(data)
    patients[patient_id]["risks"], patients[patient_id]["causalChains"] = calculate_risks(patients[patient_id])
    return jsonify({"success": True, "patient": patients[patient_id]})


@app.route("/api/patients/<patient_id>", methods=["DELETE"])
def delete_patient(patient_id):
    if patient_id in patients:
        del patients[patient_id]
    return jsonify({"success": True})


@app.route("/api/chat/<patient_id>", methods=["POST"])
def chat_with_agent(patient_id):
    user_message = request.json.get("message", "")
    patient = patients.get(patient_id)

    history = chat_histories.get(patient_id, [])
    history.append({
        "sender": "user",
        "message": user_message,
        "timestamp": datetime.now().isoformat()
    })

    context = {
        "patient_id": patient_id,
        "patient": patient,
        "message": user_message
    }

    try:
        import urllib.request
        import json as json_lib
        req = urllib.request.Request(
            EXTERNAL_AGENT_URL,
            data=json_lib.dumps(context).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=30) as response:
            agent_response = json_lib.loads(response.read().decode("utf-8"))
    except Exception as e:
        agent_response = {"response": f"Error connecting to agent: {str(e)}"}

    history.append({
        "sender": "agent",
        "message": agent_response.get("response", "No response"),
        "timestamp": datetime.now().isoformat()
    })

    chat_histories[patient_id] = history

    return jsonify({
        "success": True,
        "response": agent_response.get("response", "No response")
    })


@app.route("/api/chat/<patient_id>/history", methods=["GET"])
def get_chat_history(patient_id):
    return jsonify(chat_histories.get(patient_id, []))


@app.route("/api/chat/<patient_id>", methods=["DELETE"])
def clear_chat_history(patient_id):
    if patient_id in chat_histories:
        del chat_histories[patient_id]
    return jsonify({"success": True})


if __name__ == "__main__":
    sample = generate_mock_patients()
    for p in sample:
        patients[p["id"]] = p

    app.run(debug=True, host="0.0.0.0", port=5000)
