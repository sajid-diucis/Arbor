from flask import Flask, jsonify, request, render_template

app = Flask(__name__)

# KFC Locations Data
LOCATIONS = {
    "kfc_basabo": {
        "name": "KFC Basabo",
        "address": "1/GA, Central Basabo, Dhaka-1214",
        "building": "Dhaka Complex (First Floor), Agomoni Cinema Hall building",
        "lat": 23.7380,
        "lng": 90.4315,
        "landmark": "Near Basabo Buddha Mandir",
        "nearby": [
            {"name": "Basabo Buddha Mandir", "type": "Religious", "distance": "200m NW"},
            {"name": "Central Basabo General Hospital", "type": "Medical", "distance": "Adjacent"},
            {"name": "Bashabo Diabetic Hospital", "type": "Medical", "distance": "300m N"},
            {"name": "Basabo Balur Math", "type": "Park", "distance": "400m SE"},
            {"name": "Basabo Mor", "type": "Intersection", "distance": "Main entry"},
            {"name": "Islami Bank ATM", "type": "Bank", "distance": "100m"},
        ],
        "local_anchors": ["Agomoni Cinema Hall Building", "Central Basabo Road", "Wahab Colony", "Patowary Goli"],
        "description": "Heart of Basabo neighborhood near the famous Buddhist Temple"
    },
    "kfc_khilgaon": {
        "name": "KFC Khilgaon",
        "address": "Holding 979, Plot 25/B, Shaheed Baki Road, Khilgaon, Dhaka-1219",
        "building": "Khilgaon Block B/C, Food Street",
        "lat": 23.7512,
        "lng": 90.4248,
        "landmark": "Near Khilgaon Flyover, Taltola Food Street",
        "nearby": [
            {"name": "Khilgaon Taltola Kacha Bazar", "type": "Market", "distance": "300m N"},
            {"name": "Taltola Mor", "type": "Intersection", "distance": "Main crossroad"},
            {"name": "Tilpapara Community Centre", "type": "Community", "distance": "400m E"},
            {"name": "Khilgaon General Hospital", "type": "Medical", "distance": "500m SE"},
            {"name": "Khilgaon Govt High School", "type": "Education", "distance": "600m W"},
            {"name": "Khilgaon Railgate", "type": "Intersection", "distance": "Entry point"},
        ],
        "local_anchors": ["Taltola Food Street", "Tilpapara Road 8", "Chowdhury Para", "Block-C & Block-A"],
        "description": "Located on Khilgaon 'Food Street' north of Khilgaon Flyover"
    }
}

# Roads/Connections
ROADS = [
    {
        "name": "Atish Dipankar Sarak",
        "description": "Main highway connecting Basabo to rest of Dhaka",
        "connects": ["kfc_basabo"]
    },
    {
        "name": "Shaheed Baki Road (Khilgaon DIT Road)",
        "description": "Main road through Khilgaon food area",
        "connects": ["kfc_khilgaon"]
    },
    {
        "name": "Khilgaon Flyover",
        "description": "Visual boundary - KFC Khilgaon is north, KFC Basabo is SE",
        "connects": ["kfc_khilgaon", "kfc_basabo"]
    }
]


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/locations", methods=["GET"])
def get_locations():
    return jsonify(LOCATIONS)


@app.route("/api/locations/<loc_id>", methods=["GET"])
def get_location(loc_id):
    location = LOCATIONS.get(loc_id)
    if not location:
        return jsonify({"error": "Location not found"}), 404
    return jsonify({"id": loc_id, **location})


@app.route("/api/roads", methods=["GET"])
def get_roads():
    return jsonify(ROADS)


@app.route("/api/nearby", methods=["GET"])
def get_nearby():
    loc_id = request.args.get("loc_id")
    if not loc_id or loc_id not in LOCATIONS:
        return jsonify({"error": "Location ID required"}), 400

    return jsonify(LOCATIONS[loc_id]["nearby"])


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5006)
