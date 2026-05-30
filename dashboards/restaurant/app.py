from flask import Flask, jsonify, request, render_template
from datetime import datetime
import uuid

app = Flask(__name__)

# Menu items
MENU = {
    "biryani": {"name": "Chicken Biryani", "price": 250, "category": "main"},
    "pizza": {"name": "Margherita Pizza", "price": 450, "category": "main"},
    "burger": {"name": "Classic Burger", "price": 180, "category": "main"},
    "pasta": {"name": "Creamy Pasta", "price": 220, "category": "main"},
    "kebab": {"name": "Seekh Kebab", "price": 280, "category": "main"},
    "biryani_sp": {"name": "Special Biryani", "price": 350, "category": "main"},
    "salad": {"name": "Caesar Salad", "price": 150, "category": "starter"},
    "soup": {"name": "Tomato Soup", "price": 90, "category": "starter"},
    "springroll": {"name": "Spring Rolls", "price": 120, "category": "starter"},
    "cola": {"name": "Coca Cola", "price": 40, "category": "drink"},
    "juice": {"name": "Fresh Orange Juice", "price": 80, "category": "drink"},
    "water": {"name": "Mineral Water", "price": 20, "category": "drink"},
    "tea": {"name": "Masala Tea", "price": 30, "category": "drink"},
    "icecream": {"name": "Vanilla Ice Cream", "price": 100, "category": "dessert"},
    "cake": {"name": "Chocolate Cake", "price": 150, "category": "dessert"},
    "faluda": {"name": "Faluda", "price": 130, "category": "dessert"},
}

# In-memory storage
orders = {}
order_counter = 1000


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/menu", methods=["GET"])
def get_menu():
    return jsonify(MENU)


@app.route("/api/orders", methods=["GET"])
def get_orders():
    return jsonify(list(orders.values()))


@app.route("/api/orders", methods=["POST"])
def create_order():
    global order_counter

    data = request.json
    items = data.get("items", [])
    customer = data.get("customer", "Walk-in")
    notes = data.get("notes", "")

    if not items:
        return jsonify({"error": "No items in order"}), 400

    order_id = f"ORD-{order_counter}"
    order_counter += 1

    order_items = []
    total = 0

    for item in items:
        item_id = item.get("id")
        qty = item.get("qty", 1)
        if item_id in MENU:
            menu_item = MENU[item_id]
            subtotal = menu_item["price"] * qty
            order_items.append({
                "id": item_id,
                "name": menu_item["name"],
                "price": menu_item["price"],
                "qty": qty,
                "subtotal": subtotal
            })
            total += subtotal

    if not order_items:
        return jsonify({"error": "Invalid items"}), 400

    order = {
        "id": order_id,
        "customer": customer,
        "items": order_items,
        "total": total,
        "status": "pending",
        "notes": notes,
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


@app.route("/api/orders/<order_id>", methods=["PUT"])
def update_order(order_id):
    """Update order items or customer info"""
    if order_id not in orders:
        return jsonify({"error": "Order not found"}), 404

    data = request.json
    items = data.get("items", [])

    order_items = []
    total = 0

    for item in items:
        item_id = item.get("id")
        qty = item.get("qty", 1)
        if item_id in MENU:
            menu_item = MENU[item_id]
            subtotal = menu_item["price"] * qty
            order_items.append({
                "id": item_id,
                "name": menu_item["name"],
                "price": menu_item["price"],
                "qty": qty,
                "subtotal": subtotal
            })
            total += subtotal

    orders[order_id]["items"] = order_items
    orders[order_id]["total"] = total
    orders[order_id]["updated_at"] = datetime.now().isoformat()

    return jsonify({"success": True, "order": orders[order_id]})


@app.route("/api/orders/<order_id>/status", methods=["PATCH"])
def update_order_status(order_id):
    if order_id not in orders:
        return jsonify({"error": "Order not found"}), 404

    new_status = request.json.get("status")
    valid_statuses = ["pending", "preparing", "ready", "delivered", "cancelled"]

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
    app.run(debug=True, host="0.0.0.0", port=5001)
