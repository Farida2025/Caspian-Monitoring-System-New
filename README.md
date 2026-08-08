# Caspian-Monitoring-System

**1st International Hackathon on Caspian Sea Environmental Digital Solutions**
## 🚀 Quick Start
**Requirements:** Python 3.10+ and `pip` installed and available in PATH.


> ⚠️ **Важно (Windows):** клонируйте репозиторий в путь, состоящий только из латинских букв 
> (например, `C:\projects\caspian-monitoring-systemm`), без кириллицы и пробелов в названиях папок. 
> Библиотека OpenCV (используется для анализа SAR-снимков) не может корректно читать файлы 
> по путям с русскими символами на Windows, что приводит к ошибке `FileNotFoundError` 
> при попытке анализа радарных снимков.

```bash
# 1. Clone the repository
git clone https://github.com/Farida2025/caspian-monitoring-systemm
cd caspian-monitoring-systemm
# 2. Go to the app folder
cd front
# 3. Install dependencies
pip install -r requirements.txt
# 4. Run the server
python emulator.py
```
> If `python` is not recognized, try `python3 emulator.py` or `py emulator.py` (common on Windows with multiple Python installs).
**5. Open the app in your browser: http://127.0.0.1:5000 **

## 1. Project Description & Alignment with the Challenge Statement

Caspian-Monitoring-System is a web-based situational-awareness platform for
environmental protection of the Caspian Sea. It combines four modules into
one dashboard:

1. **📡 AIS Monitoring & Dark Ship Detection** — real-time vessel tracking on
   a map, detection of AIS transponder loss ("dark ship" behaviour often
   linked to illegal discharge), geofencing of the North Caspian nature
   reserve.
2. **🛰️ Sentinel-1 SAR Radar Oil-Spill Detection (ML)** — Dark Spot Detection
   workflow over SAR imagery, with spill area/volume and threat-level
   estimation.
3. **📢 Citizen Eco-Reporting** — a form for the public to report violations
   with photo, geolocation, and description, stored in SQLite.

**Relevance to the Challenge:** the Caspian seal and sturgeon populations
have declined by ~90% over the past decades, and an estimated 120,000 tons of
oil enter the sea annually from leaks and illegal discharges. The project addresses
this directly by combining vessel telemetry, satellite radar analysis, and
citizen reporting into one early-detection tool for regional ecological
inspectors and the public.

## 2. Team

| Role | Name |
|------|------|
| Project Manager | Farida |
| Backend Developer | Kydyr |
| Frontend Developer | Baldauren |
| ML Engineer | Ilyas |

## 3. Technology Stack

| Layer | Technology |
|---|---|
| Frontend | HTML / CSS / vanilla JS, Leaflet.js (maps) |
| Backend | Python, Flask (REST API + WebSocket via `flask-sock`, single port) |
| Database | SQLite (`caspian.db`) |
| ML module | NumPy-based `Caspian-SAR-OilNet-v2` inference layer for SAR dark-spot segmentation |
| Data simulation | Custom AIS fleet emulator (Aktau ↔ Kashagan routes) |

## 4. Repository Structure

```
Caspian_Hackathon/
├── README.md
└── front/
    ├── index.html             # application markup (4 tabs)
    ├── app.js                 # all client-side logic (map, WebSocket, quiz, report form)
    ├── styles.css             # UI styling
    ├── emulator.py            # Flask API + WebSocket AIS telemetry emulator
    ├── database.py            # SQLite access layer (reports, telemetry_logs, sar_ml_detections, quiz_bank)
    ├── ml_model.py            # oil-spill detection inference layer
    ├── requirements.txt       # Python dependencies (Flask, flask-sock, numpy, opencv-python-headless)
    ├── start.sh               # server launch script
    └── images/                # images for citizen reports
    └── sar_engine/            # raw SAR sample images + sar_processor.py (OpenCV analysis)
    └── sar_output/            # generated raw/mask PNGs from SAR analysis (auto-created)
    └── caspian.db             # SQLite database (auto-created on first run)
```

## 5. Setup & Launch Instructions

**Requirements:** Python 3.10+, pip.



- **Flask REST API** on `http://127.0.0.1:5000` — serves `index.html`/static
  assets and the following routes:
  - `GET /api/telemetry/status` — current fleet state (HTTP fallback if WebSocket is unavailable)
  - `POST /api/sar/analyze` — oil-spill detection inference for a given `sample_id` and `sensitivity`
  - `GET/POST /api/reports` — list / submit citizen eco-reports
  - `GET /api/quiz` — quiz questions from `quiz_bank`
  - `GET /api/system/architecture` — reported status of each system layer
  - `POST /api/downtime-calc` — demurrage/ecological-fine calculator
- **WebSocket endpoint** for real-time AIS telemetry at `ws://127.0.0.1:5000/ws` (same host/port as the HTTP API, served via `flask-sock`; broadcasts vessel updates every 2s)
- **SQLite database** `caspian.db`, created on first run inside `front/`, with tables
  `reports`, `telemetry_logs`, `sar_ml_detections`, `quiz_bank`, pre-populated with seed data.


## 6. MVP Functionality (per module)

| Module | What it does |
|---|---|
| AIS Monitoring | Two simulated vessels move along preset routes; AIS-loss and geofence-violation events trigger UI alarms and a push notification. |
| SAR Oil-Spill Detection | Three preset scenarios (Kashagan, Aktau port, clean baseline); a sensitivity slider recomputes spill area/volume/threat level and regenerates the visualization. |
| Citizen Reporting | Form with photo upload (base64 preview), interactive map picker for coordinates, and persistence to both `localStorage` and the backend SQLite database. |

## 7. ⚠️ Transparency Note on Simulated Components

To comply with Section 10.3 ("consistency between declared functionality and
its actual implementation"), the following is disclosed explicitly:

- **AIS telemetry is synthetically generated** by `emulator.py` (scripted
  routes with random drift) — it is **not** a live feed from a real AIS
  provider (e.g. AISHub, MarineTraffic).
- **The SAR "ML model" (`Caspian Dark-Spot Detector`) is a classical Dark
  Spot Detection layer, not a trained neural network.** It reads a real
  JPG image for the selected `sample_id` from `sar_engine/raw/`, converts
  it to grayscale, and applies a real OpenCV threshold + morphological
  open/close (`cv2.threshold`, `cv2.morphologyEx`) to segment dark pixels.
  Spill area and volume are computed directly from the resulting pixel
  count (pixel area × fixed 10m ground resolution, then a fixed
  km²→tons coefficient) — not estimated by a model. There is **no trained
  U-Net/ResNet checkpoint** behind it, and the model does not output a
  confidence score: `model_metadata.confidence_score` is explicitly
  reported as `"N/A (threshold algorithm, not an ML classifier)"` rather
  than a fabricated number.
- Citizen-report photo classification (`classify_marine_photo`) is a
  placeholder stub with fixed per-category labels and a randomized
  confidence value — it does not perform real image analysis on the
  uploaded photo. The UI no longer displays this fabricated confidence
  next to citizen reports, to avoid implying an analysis that didn't happen.
- Citizen reports are cached in `localStorage` for instant UI feedback, but
  the "saved to SQLite" confirmation is only shown after the backend
  actually responds; if the backend is unreachable, the entry is explicitly
  marked as saved locally only.

This is presented as a **functional MVP / interactive prototype**: the SAR
detection and AIS-loss alerting logic are real and run on real (or
real-format) input, while the underlying data sources — live AIS feed and
production-grade satellite tasking — are simulated/sample-based, as is
expected of an MVP built during the hackathon window.

## 8. Originality Statement

This project was built from scratch during the Hackathon development window
(Aug 5–7). It does not repackage an existing commercial product. Third-party
code used is limited to open-source libraries (Flask, `websockets`, NumPy,
Leaflet.js), all under permissive licenses, used via standard package
imports/CDN — no proprietary or unlicensed third-party source code is
included.

## 9. Future Development & Scalability

- Replace the AIS emulator with a live feed (AISHub / MarineTraffic API) filtered to the Caspian bounding box.
- Replace the placeholder inference layer with a trained U-Net/ResNet model on real Sentinel-1 GRD imagery (Copernicus Open Access Hub), with the current API contract (`/api/sar/analyze`) kept stable.
- Move citizen-report photo storage from base64/local caching to object storage (e.g. S3-compatible) with backend-side thumbnailing.
- Add authentication/roles for inspectors vs. citizens, and a moderation queue for submitted reports.
- Migrate SQLite to PostgreSQL/PostGIS for spatial querying at scale.

## 10. Presentation

- GitHub repository: https://github.com/Farida2025/caspian-monitoring-systemm.git

