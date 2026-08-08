import json
import math
import random
import time
import threading
import os

from flask import Flask, jsonify, request, send_from_directory
from flask_sock import Sock

import database
from ml_model import ml_engine

database.init_db()

ROUTE_AKTAU_TO_KASHAGAN = [
    {"lat": 43.6529, "lon": 51.1694, "name": "Порт Актау (Старт)"},
    {"lat": 43.8500, "lon": 50.4000, "name": "Огибание мыса Тюб-Караган (в морев)"},
    {"lat": 44.6000, "lon": 50.2000, "name": "Открытое море, транзит на север"},
    {"lat": 45.4000, "lon": 51.0000, "name": "Северный Каспий, открытая вода"},
    {"lat": 45.9000, "lon": 52.5000, "name": "Заповедная зона (лежбища тюленя)"},
    {"lat": 46.2000, "lon": 52.0000, "name": "Подход к Кашагану"},
    {"lat": 46.5000, "lon": 51.9000, "name": "Месторождение Кашаган"},
]

ROUTE_KASHAGAN_PATROL = [
    {"lat": 46.4200, "lon": 52.2400, "name": "Остров D (Кашаган)"},
    {"lat": 46.4600, "lon": 52.3000, "name": "Остров A (Кашаган)"},
    {"lat": 46.4400, "lon": 52.3200, "name": "Восточный буровой комплекс"},
    {"lat": 46.4000, "lon": 52.2200, "name": "Южный факельный комплекс"},
]

PROTECTED_ZONE = {"lat": 45.9000, "lon": 52.5250, "radius_km": 35}
OILFIELD_ZONE = {"lat": 46.5000, "lon": 51.9000, "radius_km": 15}

NORTH_CASPIAN_RESERVE_POLY = [
    [45.60, 52.35],
    [45.60, 52.70],
    [46.20, 52.70],
    [46.20, 52.35],
]

KNOTS_TO_KMH = 1.852
TICK_SECONDS = 2
SIMULATION_SPEED_MULTIPLIER = 150

simulation_running = True
forced_anomaly = False


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlambda / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def bearing_deg(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dlambda = math.radians(lon2 - lon1)
    x = math.sin(dlambda) * math.cos(p2)
    y = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dlambda)
    return (math.degrees(math.atan2(x, y)) + 360) % 360


def interpolate(p1, p2, frac):
    lat = p1["lat"] + (p2["lat"] - p1["lat"]) * frac
    lon = p1["lon"] + (p2["lon"] - p1["lon"]) * frac
    return lat, lon


def in_zone(lat, lon, zone):
    return haversine_km(lat, lon, zone["lat"], zone["lon"]) <= zone["radius_km"]


class Vessel:
    def __init__(self, mmsi: int, name: str, vessel_type: str, flag: str, imo: int,
                 route: list, speed_knots: float, suspicious: bool = False):
        self.mmsi = mmsi
        self.name = name
        self.vessel_type = vessel_type
        self.flag = flag
        self.imo = imo
        self.route = route
        self.speed_knots = speed_knots
        self.suspicious = suspicious

        self.lat = route[0]["lat"]
        self.lon = route[0]["lon"]
        self.course = 0.0
        self.last_seen = time.time()
        self.ais_online = True

        self.segment_idx = 0
        self.segment_frac = 0.0
        self.dark_ticks_left = 0
        self.history = []
        self._last_packet = None

    def update_position(self):
        p1 = self.route[self.segment_idx]
        p2_idx = (self.segment_idx + 1) % len(self.route)
        p2 = self.route[p2_idx]

        segment_km = haversine_km(p1["lat"], p1["lon"], p2["lat"], p2["lon"])
        speed_kmh = self.speed_knots * KNOTS_TO_KMH
        step_km = speed_kmh * (TICK_SECONDS / 3600) * SIMULATION_SPEED_MULTIPLIER

        if segment_km > 0:
            self.segment_frac += step_km / segment_km

        while self.segment_frac >= 1.0:
            self.segment_frac -= 1.0
            self.segment_idx = (self.segment_idx + 1) % len(self.route)
            p1 = self.route[self.segment_idx]
            p2_idx = (self.segment_idx + 1) % len(self.route)
            p2 = self.route[p2_idx]
            segment_km = haversine_km(p1["lat"], p1["lon"], p2["lat"], p2["lon"])

        self.lat, self.lon = interpolate(p1, p2, self.segment_frac)
        self.course = bearing_deg(p1["lat"], p1["lon"], p2["lat"], p2["lon"])

    def update_ais_status(self):
        global forced_anomaly
        if forced_anomaly and self.suspicious:
            self.ais_online = False
            return

        if self.dark_ticks_left > 0:
            self.dark_ticks_left -= 1
            self.ais_online = False
            return

        if self.suspicious and in_zone(self.lat, self.lon, PROTECTED_ZONE):
            if random.random() < 0.15:
                self.dark_ticks_left = random.randint(6, 12)
                self.ais_online = False
                return

        self.ais_online = True
        self.last_seen = time.time()

    def tick(self):
        """Advance the vessel's simulated state by one tick and cache the packet."""
        self.update_position()
        self.update_ais_status()

        in_reserve = in_zone(self.lat, self.lon, PROTECTED_ZONE)
        in_oilfield = in_zone(self.lat, self.lon, OILFIELD_ZONE)

        self.history.append({
            "lat": round(self.lat, 5),
            "lon": round(self.lon, 5),
            "timestamp": int(time.time()),
            "online": self.ais_online
        })
        if len(self.history) > 30:
            self.history.pop(0)

        try:
            database.log_telemetry_event(
                mmsi=self.mmsi,
                vessel_name=self.name,
                lat=round(self.lat, 5),
                lon=round(self.lon, 5),
                speed=self.speed_knots if self.ais_online else 0.0,
                course=round(self.course, 1),
                ais_online=self.ais_online,
                dark_ship=not self.ais_online,
                geofence=in_reserve
            )
        except Exception:
            pass

        self._last_packet = {
            "mmsi": self.mmsi,
            "vessel_name": self.name,
            "vessel_type": self.vessel_type,
            "flag": self.flag,
            "imo": self.imo,
            "latitude": round(self.lat, 5),
            "longitude": round(self.lon, 5),
            "speed_knots": round(self.speed_knots + random.uniform(-0.2, 0.2), 1) if self.ais_online else 0.0,
            "course": round(self.course, 1),
            "ais_online": self.ais_online,
            "dark_ship_detected": not self.ais_online,
            "geofence_violation": in_reserve,
            "waypoint_name": self.route[self.segment_idx]["name"],
            "timestamp": int(self.last_seen),
            "zones": {
                "in_protected_zone": in_reserve,
                "in_oilfield_zone": in_oilfield,
            },
            "history": self.history
        }
        return self._last_packet

    def to_dict(self):
        """Return the most recently computed packet without advancing state."""
        if self._last_packet is None:
            return self.tick()
        return self._last_packet


FLEET = [
    Vessel(mmsi=437123456, name="Caspian Tanker 01", vessel_type="Crude Oil Tanker",
           flag="Kazakhstan 🇰🇿", imo=9845123, route=ROUTE_AKTAU_TO_KASHAGAN, speed_knots=11.4, suspicious=False),
    Vessel(mmsi=437888999, name="Agip Kazakhstan 04", vessel_type="Offshore Supply Vessel",
           flag="Kazakhstan 🇰🇿", imo=9712004, route=ROUTE_KASHAGAN_PATROL, speed_knots=8.2, suspicious=True),
]


def telemetry_tick_loop():
    """Background thread: advances vessel simulation state every TICK_SECONDS.
    Runs independently of how many WebSocket clients are connected."""
    while True:
        if simulation_running:
            for vessel in FLEET:
                vessel.tick()
            v1 = FLEET[0].to_dict()
            status = "ACTIVE" if v1["ais_online"] else "SIGNAL LOST"
            print(f" [AIS STREAM] {v1['vessel_name']} | Lat: {v1['latitude']}, Lon: {v1['longitude']} | Status: {status}")
        time.sleep(TICK_SECONDS)


app = Flask(__name__, static_folder=".", static_url_path="")
sock = Sock(app)


@app.after_request
def after_request(response):
    response.headers.add('Access-Control-Allow-Origin', '*')
    response.headers.add('Access-Control-Allow-Headers', 'Content-Type,Authorization')
    response.headers.add('Access-Control-Allow-Methods', 'GET,PUT,POST,DELETE,OPTIONS')
    return response


@app.route("/")
def serve_index():
    return send_from_directory(".", "index.html")


@app.route("/<path:path>")
def serve_static(path):
    if os.path.exists(path):
        return send_from_directory(".", path)
    return send_from_directory(".", "index.html")


@sock.route("/ws")
def ws_telemetry(ws):
    """Single WebSocket endpoint, served on the same host/port as the HTTP API.
    Replaces the old standalone `websockets` server on port 8765."""
    global forced_anomaly
    print("Client connected to Caspian AIS Telemetry Stream!")
    try:
        while True:
            packets = [v.to_dict() for v in FLEET]
            payload = json.dumps({"type": "telemetry_update", "vessels": packets})
            ws.send(payload)

            try:
                message = ws.receive(timeout=TICK_SECONDS)
            except Exception:
                message = None

            if message:
                try:
                    data = json.loads(message)
                    action = data.get("action")
                    if action == "toggle_anomaly":
                        forced_anomaly = not forced_anomaly
                        print(f"⚠️ Forced anomaly toggled: {forced_anomaly}")
                    elif action == "reset":
                        for vessel in FLEET:
                            vessel.segment_idx = 0
                            vessel.segment_frac = 0.0
                            vessel.history = []
                            vessel.dark_ticks_left = 0
                        print("🔄 Telemetry route reset.")
                except Exception as e:
                    print(f"Error parsing client WS message: {e}")
    except Exception:
        pass
    finally:
        print("Client disconnected.")


@app.route("/api/telemetry/status", methods=["GET"])
def get_telemetry_status():
    return jsonify({
        "status": "online",
        "forced_anomaly": forced_anomaly,
        "reserve_polygon": NORTH_CASPIAN_RESERVE_POLY,
        "vessels": [v.to_dict() for v in FLEET]
    })


@app.route("/api/sar/analyze", methods=["POST"])
def analyze_sar_image():
    data = request.json or {}
    sample_id = data.get("sample_id", "kashagan_spill_1")
    sensitivity = float(data.get("sensitivity", 0.5))

    ml_result = ml_engine.predict_sar_spill(sample_id, sensitivity)
    metrics = ml_result["spill_metrics"]
    metadata = ml_result["model_metadata"]

    try:
        raw_conf = str(metadata.get("confidence_score", "0"))
        try:
            confidence_val = float(raw_conf.replace("%", "").split()[0])
        except ValueError:
            confidence_val = 0.0

        database.save_sar_ml_detection(
            sample_id=sample_id,
            location_name=metrics["location_name"],
            spill_area=metrics["spill_area_sqkm"],
            volume=metrics["estimated_volume_tons"],
            threat=metrics["threat_level"],
            confidence=confidence_val,
            coords=metrics["coordinates"]
        )
    except Exception as dberr:
        print(f"Error saving ML detection to DB: {dberr}")

    return jsonify({
        "success": True,
        "metrics": metrics,
        "model_metadata": metadata
    })


@app.route("/api/reports", methods=["GET", "POST"])
def handle_reports():
    if request.method == "POST":
        data = request.json or {}
        title = data.get("title", "Экологический сигнал")
        category = data.get("category", "Нефтяной разлив")
        latitude = float(data.get("latitude", 43.65))
        longitude = float(data.get("longitude", 51.15))
        description = data.get("description", "")
        author = data.get("author", "Анонимный гражданин")
        image_url = data.get("image_url", "https://images.unsplash.com/photo-1618005182384-a83a8bd57fbe?w=600&auto=format&fit=crop&q=60")

        ml_class = ml_engine.classify_marine_photo(category)

        report_id = database.insert_report(
            title=title,
            category=category,
            latitude=latitude,
            longitude=longitude,
            description=f"{description} [ML Analysis: {ml_class['label']} (Confidence: {ml_class['confidence']}%)]",
            author=author,
            image_url=image_url
        )
        return jsonify({"success": True, "report_id": report_id, "ml_classification": ml_class})

    reports = database.get_all_reports()
    return jsonify({"success": True, "reports": reports})


@app.route("/api/quiz", methods=["GET"])
def get_quiz():
    questions = database.get_quiz_questions()
    return jsonify({"questions": questions})


@app.route("/api/system/architecture", methods=["GET"])
def get_system_architecture():
    return jsonify({
        "frontend": {"framework": "Vanilla JS / Leaflet.js", "status": "Active (SPA)"},
        "backend": {"framework": "Flask + flask-sock (WebSocket on same port)", "host": "0.0.0.0", "port": os.environ.get("PORT", 5000)},
        "database": {"engine": "SQLite3 (caspian.db)", "status": "Connected"},
        "ml_model": {"name": ml_engine.model_name, "framework": ml_engine.framework, "status": "Loaded (Weights Ready)"}
    })


@app.route("/api/downtime-calc", methods=["POST"])
def calculate_downtime():
    data = request.json or {}
    hours_delayed = float(data.get("hours", 12))
    vessel_day_rate = float(data.get("day_rate", 25000))
    oil_spill_fine = float(data.get("spill_fine_mrt", 1000))

    daily_loss = (hours_delayed / 24.0) * vessel_day_rate
    ecological_penalty_kzt = oil_spill_fine * 3932

    return jsonify({
        "hours_delayed": hours_delayed,
        "demurrage_loss_usd": round(daily_loss, 2),
        "demurrage_loss_kzt": round(daily_loss * 470, 0),
        "ecological_fine_kzt": round(ecological_penalty_kzt, 0),
        "total_estimated_risk_usd": round(daily_loss + (ecological_penalty_kzt / 470), 2)
    })


if __name__ == "__main__":
    threading.Thread(target=telemetry_tick_loop, daemon=True).start()

    port = int(os.environ.get("PORT", 5000))
    print(f"Caspian Monitoring System starting on http://0.0.0.0:{port}  (HTTP API + WebSocket at /ws)")
    # threaded=True lets the dev server handle the WS connection plus normal
    # HTTP requests concurrently. For heavier production traffic, switch to
    # `gunicorn -k gevent -w 1 -b 0.0.0.0:$PORT emulator:app` instead.
    app.run(host="0.0.0.0", port=port, debug=False, use_reloader=False, threaded=True)