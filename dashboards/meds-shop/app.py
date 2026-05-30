from flask import Flask, jsonify, request, render_template
from datetime import datetime
import json
import os

app = Flask(__name__)

# Load medicines from JSON file
MEDICINE_FILE = os.path.join(os.path.dirname(__file__), "..", "..", "arbor-main-folder", "medicine-list.json")

with open(MEDICINE_FILE, "r", encoding="utf-8") as f:
    medicine_data = json.load(f)

# Convert list to dict with id as key
MEDICINES = {med["id"]: med for med in medicine_data["medicines"]}

# Categories mapping
CATEGORIES = medicine_data.get("categories", {
    "pain": "Pain Relief",
    "gastric": "Gastric",
    "antibiotic": "Antibiotics",
    "allergy": "Allergy",
    "bp": "Blood Pressure"
})

# Orders storage
orders = {}
order_counter = 1000


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/medicines", methods=["GET"])
def get_medicines():
    category = request.args.get("category")
    rx_only = request.args.get("prescription")

    filtered = MEDICINES
    if category:
        filtered = {k: v for k, v in filtered.items() if v["category"] == category}
    if rx_only == "true":
        filtered = {k: v for k, v in filtered.items() if v["prescription"]}
    elif rx_only == "false":
        filtered = {k: v for k, v in filtered.items() if not v["prescription"]}

    return jsonify(filtered)


@app.route("/api/medicines/<medicine_id>", methods=["GET"])
def get_medicine(medicine_id):
    medicine = MEDICINES.get(medicine_id)
    if not medicine:
        return jsonify({"error": "Medicine not found"}), 404
    return jsonify({"id": medicine_id, **medicine})


@app.route("/api/categories", methods=["GET"])
def get_categories():
    return jsonify(CATEGORIES)


@app.route("/api/cheapest", methods=["GET"])
def get_cheapest():
    """Get cheapest option per generic"""
    generics = {}
    for med in MEDICINES.values():
        gen = med["generic"]
        if gen not in generics or med["price"] < generics[gen]["price"]:
            generics[gen] = med

    return jsonify(list(generics.values()))


@app.route("/api/orders", methods=["GET"])
def get_orders():
    return jsonify(list(orders.values()))


@app.route("/api/orders", methods=["POST"])
def create_order():
    """Agent places order: {"items": [{"id": "paracetamol_ampol", "qty": 2}], "customer": "Rahim", "address": "Dhaka", "phone": "01XXX", "prescription": "..."}"""
    global order_counter

    data = request.json
    items = data.get("items", [])
    customer = data.get("customer", "Guest")
    address = data.get("address", "")
    phone = data.get("phone", "")
    prescription = data.get("prescription", "")

    if not items:
        return jsonify({"error": "No items in order"}), 400

    order_id = f"MED-{order_counter}"
    order_counter += 1

    order_items = []
    total = 0

    for item in items:
        medicine_id = item.get("id")
        qty = item.get("qty", 1)
        if medicine_id in MEDICINES:
            medicine = MEDICINES[medicine_id]
            subtotal = medicine["price"] * qty
            order_items.append({
                "id": medicine_id,
                "name": medicine["name"],
                "generic": medicine["generic"],
                "manufacturer": medicine["manufacturer"],
                "price": medicine["price"],
                "qty": qty,
                "subtotal": subtotal,
                "rx": medicine["prescription"]
            })
            total += subtotal

    if not order_items:
        return jsonify({"error": "Invalid items"}), 400

    # Delivery fee
    delivery_fee = 0 if total >= 500 else 80
    grand_total = total + delivery_fee

    order = {
        "id": order_id,
        "customer": customer,
        "address": address,
        "phone": phone,
        "items": order_items,
        "subtotal": total,
        "delivery_fee": delivery_fee,
        "total": grand_total,
        "has_prescription": bool(prescription),
        "status": "pending",
        "created_at": datetime.now().isoformat()
    }

    orders[order_id] = order
    return jsonify({"success": True, "order": order}), 201


@app.route("/api/orders/<order_id>", methods=["GET"])
def get_order(order_id):
    order = orders.get(order_id)
    if not order:
        return jsonify({"error": "Order not found"}), 404
    return jsonify(order)


@app.route("/api/orders/<order_id>/status", methods=["PATCH"])
def update_order_status(order_id):
    if order_id not in orders:
        return jsonify({"error": "Order not found"}), 404

    new_status = request.json.get("status")
    valid_statuses = ["pending", "verified", "preparing", "shipped", "delivered", "cancelled"]

    if new_status not in valid_statuses:
        return jsonify({"error": "Invalid status"}), 400

    orders[order_id]["status"] = new_status
    orders[order_id]["updated_at"] = datetime.now().isoformat()

    return jsonify({"success": True, "order": orders[order_id]})


@app.route("/api/orders/<order_id>", methods=["DELETE"])
def cancel_order(order_id):
    if order_id in orders:
        orders[order_id]["status"] = "cancelled"
        orders[order_id]["cancelled_at"] = datetime.now().isoformat()
    return jsonify({"success": True})


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5004)
