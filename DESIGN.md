# System Design & Architecture

This document describes the high-level design, pipeline stages, and AI-assisted logic incorporated into the Store Intelligence CCTV Retail Analytics project.

---

## 1. End-to-End Pipeline Architecture

The system is structured as a decoupled time-series ingestion and aggregation pipeline:

```mermaid
graph LR
    CCTV[CCTV Video Feed] -->|Frame Stream| Tracker[YOLOTracker]
    Tracker -->|Local Coordinates| Emitter[EventEmitter FSM]
    Emitter -->|REST POST JSON| API[FastAPI Ingest API]
    API -->|Session & Event Mapping| DB[(SQLite Database)]
    DB -->|Aggregations| Services[Analytics Engine]
    Services -->|JSON response| UI[Streamlit Dashboard]
```

1. **CV Processing**: Local video frames are evaluated using deep learning detection models.
2. **State Translation**: Footfall coordinates are mapped to layout zones. Bounding box entries/exits trigger specific state movements.
3. **Data Ingestion**: A REST API persists events and establishes unique visitor sessions.
4. **Data Aggregation**: Metrics (conversion, dwell times, queue wait durations) are calculated from historical session data.
5. **Insights Console**: Telemetry and CCTV streams are visualized on a graphical dashboard.

---

## 2. Key AI-Assisted Design Decisions

### A. upper-Torso HSV Staff Exclusion
To ensure customer conversion metrics are accurate, staff members must be excluded. Rather than attempting full-body classification (which is prone to errors due to varying lighting, pants, or hair colors), the system isolates the **upper-middle chest/torso region** (specifically between 20% to 65% of the bounding box height and 15% to 85% of its width). 
* **HSV Analysis**: Scans this cropped torso region for solid black uniforms (Hue: 0-180, Saturation: 0-255, Value: 0-65).
* **Thresholding**: If the solid black pixel ratio exceeds **15%**, the visitor is flagged as staff, and their track ID is retroactively pruned from customer KPIs.

### B. Finite State Machine (FSM) Transitions
The visitor journey is tracked as a series of state changes to record shopping behaviors:
* **ENTRY**: Track initialized near entry camera.
* **ZONE_ENTER / ZONE_EXIT**: Logged as visitors enter and leave specific polygon coordinates (Apparel, Cosmetics, Footwear).
* **BILLING_QUEUE_JOIN**: Triggered when a visitor dwells in the queue polygon.
* **BILLING_QUEUE_ABANDON**: Triggered if a visitor exits the queue zone directly to the outside after waiting for over 15 seconds without hitting the checkout desk.
* **EXIT**: Session termination and transaction correlation.
