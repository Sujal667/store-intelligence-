# End-to-End Store Intelligence System (CCTV Retail Analytics)

An advanced retail analytics and computer vision pipeline that processes multiple physical CCTV camera streams (Entry, Floor, Billing), tracks visitor journeys via YOLOv8 and ByteTrack, maps coordinate transitions onto layout polygons, and serves real-time retail intelligence (conversion rates, queue depth, queue abandonment, spatial heatmaps, and active anomaly alerts) to a high-end dashboard.

---

## Technical Stack
- **Deep Learning / CV**: Python, OpenCV, Ultralytics YOLOv8, ByteTrack/DeepSORT logic, Shapely (spatial math)
- **Data & Storage**: PostgreSQL (with SQLite fail-safes), SQLAlchemy ORM, Pandas
- **APIs & Backend**: FastAPI, Pydantic, Uvicorn
- **Presentation**: Streamlit, Plotly, CSS Glassmorphism
- **Deployment**: Docker, Docker Compose

---

## Directory Structure
```text
store-intelligence/
├── .dockerignore              # Excludes local artifacts from Docker builds
├── .env.example              # Environment variable template
├── .gitignore                # Excludes .venv, local SQLite DBs, logs, and .mp4 clips
├── .python-version           # Pins Python 3.13.2 for cloud builds (Render)
├── render.yaml               # One-click Render Blueprint (Postgres + API + Dashboard)
├── Dockerfile                # Packages system and python dependencies
├── docker-compose.yml        # Orchestrates Postgres, FastAPI backend, and Streamlit
├── requirements.txt          # Full local dependencies (includes YOLOv8, OpenCV, PyTorch)
├── requirements-render.txt   # Lightweight cloud dependencies for Render web services
├── store_layout.json         # Spatial boundary configurations for cameras
├── pos_transactions.csv      # Mapped transactional sales history
├── run.sh                    # One-command batch CCTV video processing script
├── project_presentation.pptx # Slide-by-slide PowerPoint presentation
├── app/
│   ├── config.py             # App environment variables & threshold configs
│   ├── database.py           # Database engine & session generator
│   ├── models.py             # SQLAlchemy entities with fast indexes
│   ├── main.py               # FastAPI router engine & health checkpoints
│   ├── cv_pipeline/
│   │   ├── zone_analyser.py  # Checks spatial coordinate overlaps in shapely polygons
│   │   ├── tracker.py        # Runs YOLOv8 person tracking + staff uniform checks
│   │   └── event_emitter.py  # FSM translating coordinates into live API events
│   ├── analytics/
│   │   ├── metric_service.py # Aggregates conversion, dwell times, & abandonment
│   │   ├── funnel.py         # Multi-stage conversion progression calculation
│   │   ├── heatmap.py        # Aggregates visits and popularity weight per zone
│   │   └── anomalies.py      # Scan database and alerts operational risks
│   └── scripts/
│       ├── seed_db.py        # Injects stores, camera profiles, and demo history
│       └── simulate_stream.py# Feeds a continuous real-time flow of shopper events
├── dashboard/
│   └── app.py                # Visual layout, gauges, and dark theme CSS
├── docs/
│   ├── DESIGN.md             # Project architecture and design documentation
│   └── CHOICES.md            # Technical justifications and stack justifications
├── pipeline/
│   └── detect.py             # Unified command-line interface for video stream tracking
└── tests/
    ├── test_pipeline.py      # Ingest event and session FSM integration tests
    ├── test_metrics.py       # Retail calculations unit tests
    └── test_anomalies.py     # Operations alerts scanner unit tests
```

---

## Event Ingestion Flow (FSM States)

```mermaid
stateDiagram-v2
    [*] --> ENTRY : Track Spawns near Entry
    ENTRY --> ZONE_ENTER : Crosses Zone Polygon Bounds
    ZONE_ENTER --> ZONE_EXIT : Crosses Zone Exit Bounds
    ZONE_ENTER --> BILLING_QUEUE_JOIN : Enters Queue Polygon
    BILLING_QUEUE_JOIN --> BILLING_QUEUE_ABANDON : Exits Queue directly without Checkout
    BILLING_QUEUE_JOIN --> ZONE_ENTER : Steps up to Checkout Desk
    ZONE_EXIT --> EXIT : Reaches Exit Camera Bounds
    EXIT --> [*] : Track Lost
```

---

## Security & Authentication

The FastAPI backend and all event ingest/metadata APIs are secured using an API Key authentication mechanism. All requests must provide the following header:
* **Header Name:** `X-API-Key`
* **Secret Key:** `081b2616e4ef414383c077b94ae9c969`

This key is pre-configured across the Streamlit Dashboard, the CV Event Emitter, and the stream simulation scripts.

---

## Step-by-Step Execution Guide (Windows Local Environment)

You can run the system either directly in a local Python environment or via multi-container Docker orchestration.

### Option A: Local Python Setup (Windows PowerShell)

#### 1. Install Dependencies
Ensure you are inside the virtual environment:
```powershell
.\.venv\Scripts\activate
pip install -r requirements.txt
```

#### 2. Seed Database Configuration
Initialize the SQLite schema (`store_intelligence.db`) and inject sample historical entries:
```powershell
.\.venv\Scripts\python.exe -m app.scripts.seed_db
```

#### 3. Spin Up the FastAPI Backend
Start the high-performance FastAPI server:
```powershell
.\.venv\Scripts\python.exe -m app.main
```
* Interactive API Swagger documentation will be available at: [http://localhost:8000/docs](http://localhost:8000/docs) (requires setting the `X-API-Key` authorize header).
* Main Ingestion endpoint: `POST http://localhost:8000/events/ingest`
* Health check status: [http://localhost:8000/health](http://localhost:8000/health)

#### 4. Launch the Real-Time Traffic Simulator
In a **new terminal tab**, boot the simulation streamer. This mimics live camera detections streaming from deep-learning bounding boxes, triggering state movements, billing checkout transactions, and queue abandonments:
```powershell
.\.venv\Scripts\python.exe -m app.scripts.simulate_stream
```

#### 5. Open the Retail Analytics Dashboard & CCTV Monitor
In a **third terminal tab**, launch the Streamlit graphical interface:
```powershell
        .\.venv\Scripts\streamlit run dashboard/app.py
```
* Streamlit dashboard will automatically open at: [http://localhost:8501](http://localhost:8501)
* Explore KPI metrics, conversion funnels, popularity heatmaps, active anomalies, and watch live CCTV video streams!

#### 6. Run Automated Testing Suite
Validate the entire pipeline, metric engine, and anomaly alerts locally:
```powershell
.\.venv\Scripts\python.exe -m unittest discover tests
```

#### 7. One-Command Batch Video Processing
Automatically start the server, process all CCTV footage clips sequentially, ingest events, and terminate the server:
```bash
./run.sh
```

#### 8. Custom Detection & Ingestion CLI
Run the tracking pipeline on any custom video clip:
```powershell
.\.venv\Scripts\python.exe pipeline/detect.py --video path/to/clip.mp4 --camera-id <camera-uuid>
```

---

### Option B: Live Cloud Deployment on Render (GitHub + `render.yaml`)

This repository includes a `render.yaml` Blueprint and `requirements-render.txt` configured for Render's Free Tier (PostgreSQL + FastAPI API + Streamlit Dashboard).

#### 1. Push `store-intelligence/` to GitHub
Make sure the root of your GitHub repository is the `store-intelligence/` directory (containing `render.yaml`, `requirements-render.txt`, `app/`, and `dashboard/`). Copy `.env.example` to `.env` only for local overrides — `.gitignore` automatically keeps `.env`, `.venv/`, `*.db`, and local `.mp4` files out of GitHub.

#### 2. Deploy via Render Blueprint
1. Log in to [Render](https://render.com) and click **New + -> Blueprint**.
2. Connect your GitHub repository. Render automatically detects `render.yaml` and provisions:
   * `store-intelligence-db` (Managed PostgreSQL)
   * `store-intelligence-api` (FastAPI backend, auto-seeded via `python -m app.scripts.seed_db`, health-checked at `/health`)
   * `store-intelligence-dashboard` (Streamlit dashboard wired to `store-intelligence-api` via `API_BASE_URL`)
3. *(Optional)* Update `API_KEY` in the `store-intelligence-shared` Environment Group in the Render Dashboard for production security.
4. *(Optional)* To stream simulated shopper traffic into your live Render API from your local machine, set `API_BASE_URL` and run:
   ```powershell
   $env:API_BASE_URL="https://<your-api-service>.onrender.com"
   .\.venv\Scripts\python.exe -m app.scripts.simulate_stream
   ```

---

### Option C: Containerized Docker Deployment

This boots a full production pipeline using standard **PostgreSQL** instead of SQLite:

#### 1. Build and Run Containers
```bash
docker-compose up --build
```
This automatically boots PostgreSQL, seeds the databases, starts the FastAPI API, and launches the Streamlit dashboard on port `8501`.

#### 2. Run the Real-Time Event Simulator
Since the simulator is designed to run locally alongside cameras, execute it to feed events into the running containers:
```powershell
.\.venv\Scripts\python.exe -m app.scripts.simulate_stream
```
Open [http://localhost:8501](http://localhost:8501) to explore live operations.

---

## Advanced CV Implementation Details

### 1. Spatial Intersection logic (`zone_analyser.py`)
Matches feet base location coordinates $(x_{mid}, y_{max})$ from the bounding box against polygon boundaries loaded from `store_layout.json` to handle perspective changes.

### 2. Intelligent Staff Exclusion & Torso Isolation
* **Torso Region Segmentation**: To prevent false-positives from black hair or trouser variations, the system crops the upper-middle torso area representing the uniform polo/shirt region (specifically between 20% to 65% of the bounding box height and 15% to 85% of its width).
* **Solid Black Dress Code Detection**: Analyzes HSV values inside the isolated torso crop. If the solid black pixel density exceeds a threshold of 15% under store lighting, the visitor is classified as a staff member.
* **Persistent ID & State Caching**: Staff sessions are persistently assigned an incremental ID (e.g. `STAFF-01`). The status is cached across event emission ticks and retroactively updates the session in the database so that staff movements are excluded from customer conversion rates, heatmaps, and dwell times.

### 3. Queue Abandonment Detection
Triggers a `BILLING_QUEUE_ABANDON` warning if a customer tracking ID dwells inside the `Billing Queue Zone` polygon for over $15$ seconds but transitions directly out of it without visiting the `Billing Desk` coordinates or registering checkout POS data.

### 4. POS Transaction Schema Mapping
The POS csv parser supports dynamic header parsing (stripping surrounding whitespaces) and auto-maps `basket_value_inr` to `basket_value` to ensure seamless transactional conversion matching.

### 5. Live CCTV Dashboard Integration
The Streamlit dashboard contains a live video monitoring expander where you can view raw video feeds or toggle on **Real-Time Computer Vision Detection** to view live tracking overlays. Customer tracks are displayed in **🟩 green** and Staff tracks in **🟥 red**. Feed completions automatically trigger dashboard reruns for instant metric refreshes.
