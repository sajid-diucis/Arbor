from flask import Flask, jsonify, request, render_template
from datetime import datetime
import uuid

app = Flask(__name__)

# Product catalog for mother & baby store
PRODUCTS = {
    # Mother Care
    "prenatal_vitamins": {"name": "Prenatal Vitamins", "price": 850, "category": "mother", "stock": 50},
    "nursing_pads": {"name": "Nursing Pads (Pack of 60)", "price": 320, "category": "mother", "stock": 80},
    "nursing_bra": {"name": "Nursing Bra", "price": 450, "category": "mother", "stock": 35},
    "postpartum_belt": {"name": "Postpartum Belt", "price": 550, "category": "mother", "stock": 25},
    "breast_pump": {"name": "Breast Pump", "price": 2500, "category": "mother", "stock": 15},
    "nipple_cream": {"name": "Nipple Cream", "price": 280, "category": "mother", "stock": 60},
    "stretch_mark_oil": {"name": "Stretch Mark Oil", "price": 420, "category": "mother", "stock": 40},
    "maternity_dress": {"name": "Maternity Dress", "price": 1200, "category": "mother", "stock": 20},

    # Baby Care
    "diapers_newborn": {"name": "Diapers Newborn (Pack 40)", "price": 550, "category": "baby", "stock": 100},
    "baby_wipes": {"name": "Baby Wipes (Pack 100)", "price": 180, "category": "baby", "stock": 150},
    "baby_shampoo": {"name": "Baby Shampoo", "price": 220, "category": "baby", "stock": 75},
    "baby_lotion": {"name": "Baby Lotion", "price": 250, "category": "baby", "stock": 60},
    "baby_powder": {"name": "Baby Powder", "price": 190, "category": "baby", "stock": 80},
    "baby_oil": {"name": "Baby Oil", "price": 240, "category": "baby", "stock": 65},
    "infant_formula": {"name": "Infant Formula", "price": 980, "category": "baby", "stock": 40},
    "baby_soap": {"name": "Baby Soap", "price": 130, "category": "baby", "stock": 90},
    "baby_blanket": {"name": "Baby Blanket", "price": 380, "category": "baby", "stock": 30},
    " Onesie": {"name": "Onesie (0-3 months)", "price": 280, "category": "baby", "stock": 45},

    # Feeding
    "feeding_bottle": {"name": "Feeding Bottle 250ml", "price": 350, "category": "feeding", "stock": 50},
    "bottle_brush": {"name": "Bottle Brush", "price": 120, "category": "feeding", "stock": 70},
    "sterilizer": {"name": "Bottle Sterilizer", "price": 1500, "category": "feeding", "stock": 20},
    "milk_powder": {"name": "Follow-on Milk Powder", "price": 1400, "category": "feeding", "stock": 35},
    "sippy_cup": {"name": "Sippy Cup", "price": 280, "category": "feeding", "stock": 55},

    # Health
    "digital_thermometer": {"name": "Digital Thermometer", "price": 320, "category": "health", "stock": 40},
    "nasal_aspirator": {"name": "Nasal Aspirator", "price": 180, "category": "health", "stock": 50},
    "baby_medicine": {"name": "Baby Medicine Kit", "price": 450, "category": "health", "stock": 25},
    "humidifier": {"name": "Cool Mist Humidifier", "price": 1800, "category": "health", "stock": 15},
}

# Storage
orders = {}
order_counter = 1000


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/products", methods=["GET"])
def get_products():
    category = request.args.get("category")
    if category:
        filtered = {k: v for k, v in PRODUCTS.items() if v["category"] == category}
        return jsonify(filtered)
    return jsonify(PRODUCTS)


@app.route("/api/products/<product_id>", methods=["GET"])
def get_product(product_id):
    product = PRODUCTS.get(product_id)
    if not product:
        return jsonify({"error": "Product not found"}), 404
    return jsonify({"id": product_id, **product})


@app.route("/api/orders", methods=["GET"])
def get_orders():
    return jsonify(list(orders.values()))


@app.route("/api/orders", methods=["POST"])
def create_order():
    """Agent places order: {"items": [{"id": "diapers_newborn", "qty": 3}], "customer": "Rahima Begum", "address": "Gulshan, Dhaka", "phone": "01XXX"}"""
    global order_counter

    data = request.json
    items = data.get("items", [])
    customer = data.get("customer", "Guest")
    address = data.get("address", "")
    phone = data.get("phone", "")

    if not items:
        return jsonify({"error": "No items in order"}), 400

    order_id = f"ORD-{order_counter}"
    order_counter += 1

    order_items = []
    total = 0

    for item in items:
        product_id = item.get("id")
        qty = item.get("qty", 1)
        if product_id in PRODUCTS:
            product = PRODUCTS[product_id]
            subtotal = product["price"] * qty
            order_items.append({
                "id": product_id,
                "name": product["name"],
                "price": product["price"],
                "qty": qty,
                "subtotal": subtotal
            })
            total += subtotal

    if not order_items:
        return jsonify({"error": "Invalid items"}), 400

    # Apply free delivery for orders over 2000
    delivery_fee = 0 if total >= 2000 else 150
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
    valid_statuses = ["pending", "confirmed", "preparing", "shipped", "delivered", "cancelled"]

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
    app.run(debug=True, host="0.0.0.0", port=5003)
