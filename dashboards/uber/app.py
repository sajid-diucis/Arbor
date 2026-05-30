from flask import Flask, jsonify, request, render_template
from datetime import datetime
import uuid
import random

app = Flask(__name__)

# Available drivers
DRIVERS = [
    {"id": "d1", "name": "Karim Ahmed", "car": "Toyota Corolla", "plate": "DH-1234", "rating": 4.8, "available": True},
    {"id": "d2", "name": "Rahim Khan", "car": "Honda Civic", "plate": "KH-5678", "rating": 4.5, "available": True},
    {"id": "d3", "name": "Jamal Hussain", "car": "Suzuki Swift", "plate": "CH-9012", "rating": 4.7, "available": True},
    {"id": "d4", "name": "Safiq Rahman", "car": "Toyota Prius", "plate": "RH-3456", "rating": 4.9, "available": True},
    {"id": "d5", "name": "Anwar Biswas", "car": "Hyundai Elantra", "plate": "DH-7890", "rating": 4.6, "available": True},
]

# Sample locations in Dhaka
LOCATIONS = [
    "Gulshan-1", "Gulshan-2", "Banani", "Uttara", "Dhanmondi-32",
    "Mohammadpur", "Mirpur-1", "Tejgaon", "Motijheel", "Bashtola",
    "Bashundhara", "Nikunja", "Kakrail", "Farmgate", "Mohakhali"
]

# Fare rates per km
FARE_PER_KM = 15

# In-memory storage
rides = {}
ride_counter = 1000


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/drivers", methods=["GET"])
def get_drivers():
    return jsonify([d for d in DRIVERS if d["available"]])


@app.route("/api/locations", methods=["GET"])
def get_locations():
    return jsonify(LOCATIONS)


@app.route("/api/rides", methods=["GET"])
def get_rides():
    return jsonify(list(rides.values()))


@app.route("/api/rides", methods=["POST"])
def create_ride():
    """Agent books a ride: {"pickup": "Gulshan-1", "dropoff": "Dhanmondi-32", "car_type": "economy"}"""
    global ride_counter

    data = request.json
    pickup = data.get("pickup")
    dropoff = data.get("dropoff")
    car_type = data.get("car_type", "economy")

    if not pickup or not dropoff:
        return jsonify({"error": "Pickup and dropoff locations required"}), 400

    # Generate random distance (3-25 km)
    distance = round(random.uniform(3, 25), 1)

    # Calculate fare based on car type
    base_fare = distance * FARE_PER_KM
    if car_type == "premium":
        fare = base_fare * 1.5
    elif car_type == "xl":
        fare = base_fare * 2
    else:
        fare = base_fare

    # Assign random available driver
    available_drivers = [d for d in DRIVERS if d["available"]]
    if not available_drivers:
        return jsonify({"error": "No drivers available"}), 400

    driver = random.choice(available_drivers)
    driver["available"] = False

    ride_id = f"RIDE-{ride_counter}"
    ride_counter += 1

    ride = {
        "id": ride_id,
        "pickup": pickup,
        "dropoff": dropoff,
        "distance": distance,
        "fare": round(fare, 0),
        "car_type": car_type,
        "driver": driver,
        "status": "requested",
        "otp": str(random.randint(1000, 9999)),
        "created_at": datetime.now().isoformat()
    }

    rides[ride_id] = ride
    return jsonify({"success": True, "ride": ride}), 201


@app.route("/api/rides/<ride_id>", methods=["GET"])
def get_ride(ride_id):
    ride = rides.get(ride_id)
    if not ride:
        return jsonify({"error": "Ride not found"}), 404
    return jsonify(ride)


@app.route("/api/rides/<ride_id>/status", methods=["PATCH"])
def update_ride_status(ride_id):
    if ride_id not in rides:
        return jsonify({"error": "Ride not found"}), 404

    new_status = request.json.get("status")
    valid_statuses = ["requested", "accepted", "in_progress", "completed", "cancelled"]

    if new_status not in valid_statuses:
        return jsonify({"error": "Invalid status"}), 400

    old_status = rides[ride_id]["status"]
    rides[ride_id]["status"] = new_status
    rides[ride_id]["updated_at"] = datetime.now().isoformat()

    # Free driver when ride completes or cancels
    if new_status in ["completed", "cancelled"]:
        driver_id = rides[ride_id]["driver"]["id"]
        for d in DRIVERS:
            if d["id"] == driver_id:
                d["available"] = True
                break

    return jsonify({"success": True, "ride": rides[ride_id]})


@app.route("/api/rides/<ride_id>/cancel", methods=["POST"])
def cancel_ride(ride_id):
    if ride_id not in rides:
        return jsonify({"error": "Ride not found"}), 404

    rides[ride_id]["status"] = "cancelled"
    rides[ride_id]["cancelled_at"] = datetime.now().isoformat()

    # Free driver
    driver_id = rides[ride_id]["driver"]["id"]
    for d in DRIVERS:
        if d["id"] == driver_id:
            d["available"] = True
            break

    return jsonify({"success": True})


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5002)
