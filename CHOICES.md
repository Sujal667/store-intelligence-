# Technology Stack & Design Choices

This document outlines the rationale behind the primary technologies and libraries selected for the Store Intelligence CCTV Retail Analytics project.

---

## 1. Computer Vision & Object Tracking

| Library / Tool | Rationale for Choice |
| :--- | :--- |
| **Ultralytics YOLOv8** | Selected for object detection due to its excellent balance of speed and localization accuracy. The pre-trained nano model (`yolov8n.pt`) runs efficiently on standard CPUs without requiring expensive GPU setups. |
| **ByteTrack** | Employed as the multi-object tracking association algorithm. It maintains visitor identities across temporary occlusion, lighting shifts, and camera blindspots by tracking low-confidence boxes rather than discarding them. |
| **Shapely** | Used for geographical/spatial geometry calculations. Translates pixel base coordinates $(x, y)$ of a visitor's feet to check for intersection inside layout polygon boundaries (defined in `store_layout.json`). |

---

## 2. Ingestion Backend & Storage

* **FastAPI**: Selected over Django or Flask for the REST backend API due to its high execution performance, asynchronous request-handling capability, clean dependency injection system, and auto-generated Swagger documentation.
* **SQLAlchemy (ORM)**: Decouples the application logic from the database layer, allowing seamless switching between local development storage (**SQLite**) and containerized production databases (**PostgreSQL**).
* **Pandas**: Used for parsing point-of-sale (POS) CSV logs and performing time-window comparisons to correlate customer exit timestamps with register transaction entries.

---

## 3. Presentation & Dashboard

* **Streamlit**: Selected for rapid prototyping of the interactive data dashboard. It allows constructing high-end user interfaces directly in Python without writing complex frontend code (HTML/CSS/React).
* **Plotly Express & Graph Objects**: Chosen to render interactive, dark-themed conversion funnels, zone popularity bar charts, and layout density heatmaps that react immediately to real-time API refreshes.
