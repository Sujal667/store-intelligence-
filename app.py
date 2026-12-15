import base64
import json
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone

# Dynamic path resolution: Add project root to Python search path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
dashboard_dir = os.path.dirname(os.path.abspath(__file__))
while dashboard_dir in sys.path:
    sys.path.remove(dashboard_dir)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import numpy as np  # type: ignore
import pandas as pd  # type: ignore
import plotly.express as px  # type: ignore
import plotly.graph_objects as go  # type: ignore
import requests  # type: ignore
import streamlit as st  # type: ignore

from app.config import settings
from app.cv_pipeline.video_utils import ensure_web_playable_mp4


@st.cache_data(show_spinner=False)
def get_playable_video(source_path: str) -> str:
    return ensure_web_playable_mp4(source_path)

# ------------------------------------------------------------------------------
# Page Config & Core Constants
# ------------------------------------------------------------------------------
st.set_page_config(
    page_title="Metro Retail Co. — Store Intelligence Dashboard",
    page_icon="🛒",
    layout="wide",
    initial_sidebar_state="expanded",
)

API_BASE_URL = settings.API_BASE_URL
API_KEY = settings.API_KEY
STORE_ID = settings.STORE_ID
VIDEO_DIR = settings.VIDEO_DIR


@st.cache_resource
def get_http_session() -> requests.Session:
    session = requests.Session()
    session.headers.update({"X-API-Key": API_KEY})
    return session


@st.cache_resource
def get_yolo_tracker(layout_path: str):
    try:
        from app.cv_pipeline.tracker import YOLOTracker  # type: ignore

        return YOLOTracker(model_weight="yolov8n.pt", layout_path=layout_path)
    except Exception as e:
        st.error(f"Error loading YOLOv8 Tracker: {e}")
        return None


def fetch_api(path: str, params: dict | None = None, timeout: int = 8) -> dict:
    try:
        resp = get_http_session().get(
            f"{API_BASE_URL}{path}", params=params, timeout=timeout
        )
        if resp.status_code == 200:
            return resp.json()
    except Exception:
        pass
    return {}


def fetch_store_data(endpoint: str, params: dict | None = None) -> dict:
    return fetch_api(f"/stores/{STORE_ID}/{endpoint}", params=params)


def format_inr(value: float, decimals: int = 0) -> str:
    """Format numbers using Indian numbering style (e.g., ₹3,24,560)."""
    neg = value < 0
    value = abs(value)
    if decimals > 0:
        s = f"{value:.{decimals}f}"
        int_part, dec_part = s.split(".")
    else:
        int_part = f"{round(value)}"
        dec_part = ""

    if len(int_part) > 3:
        last3 = int_part[-3:]
        rest = int_part[:-3]
        groups = []
        while len(rest) > 2:
            groups.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.append(rest)
        formatted = ",".join(reversed(groups)) + "," + last3
    else:
        formatted = int_part

    sign = "-" if neg else ""
    return f"{sign}₹{formatted}" + (f".{dec_part}" if decimals > 0 else "")


@st.cache_data(ttl=60)
def get_camera_preview_b64(video_path: str, frame_pos: int = 45) -> str | None:
    """Extracts a lightweight JPEG thumbnail from a video clip for fast 2x2 grid rendering."""
    if not video_path or not os.path.exists(video_path):
        return None
    try:
        import cv2  # type: ignore

        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            return None
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
        target_frame = min(frame_pos, max(0, total - 1))
        cap.set(cv2.CAP_PROP_POS_FRAMES, target_frame)
        ret, frame = cap.read()
        if not ret:
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ret, frame = cap.read()
        cap.release()
        if not ret or frame is None:
            return None
        thumb = cv2.resize(frame, (520, 292))
        ok, buf = cv2.imencode(".jpg", thumb, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
        if not ok:
            return None
        return base64.b64encode(buf.tobytes()).decode("ascii")
    except Exception:
        return None


# ------------------------------------------------------------------------------
# Premium Midnight Glassmorphism CSS (Matched to Reference Design)
# ------------------------------------------------------------------------------
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

    html, body, [class*="css"] {
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    }

    /* Main App Canvas */
    .stApp {
        background:
            radial-gradient(circle at 18% 0%, rgba(109, 40, 217, 0.18) 0%, transparent 45%),
            radial-gradient(circle at 85% 10%, rgba(56, 189, 248, 0.10) 0%, transparent 40%),
            #070814;
        color: #e2e8f0;
    }

    /* Reduce top padding so executive cockpit fits cleanly */
    .block-container {
        padding-top: 1.15rem !important;
        padding-bottom: 1.5rem !important;
        padding-left: 1.5rem !important;
        padding-right: 1.5rem !important;
        max-width: 100% !important;
    }

    header[data-testid="stHeader"] {
        background: transparent !important;
        height: 2.2rem !important;
    }

    /* Sidebar Styling */
    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #0c0e1d 0%, #090b17 100%) !important;
        border-right: 1px solid rgba(139, 92, 246, 0.18) !important;
        min-width: 245px !important;
        max-width: 265px !important;
    }
    section[data-testid="stSidebar"] .block-container {
        padding-top: 0.9rem !important;
        padding-left: 0.85rem !important;
        padding-right: 0.85rem !important;
    }

    /* Sidebar Nav Buttons */
    section[data-testid="stSidebar"] div.stButton > button {
        justify-content: flex-start !important;
        text-align: left !important;
        border-radius: 10px !important;
        padding: 0.52rem 0.85rem !important;
        font-size: 0.9rem !important;
        font-weight: 500 !important;
        margin-bottom: 2px !important;
        transition: all 0.18s ease !important;
        border: 1px solid transparent !important;
    }
    section[data-testid="stSidebar"] div.stButton > button[kind="primary"] {
        background: linear-gradient(90deg, #7c3aed 0%, #4f46e5 100%) !important;
        color: #ffffff !important;
        font-weight: 600 !important;
        box-shadow: 0 4px 16px rgba(124, 58, 237, 0.35) !important;
        border: 1px solid rgba(167, 139, 250, 0.35) !important;
    }
    section[data-testid="stSidebar"] div.stButton > button[kind="secondary"] {
        background: transparent !important;
        color: #94a3b8 !important;
    }
    section[data-testid="stSidebar"] div.stButton > button[kind="secondary"]:hover {
        background: rgba(139, 92, 246, 0.10) !important;
        color: #f8fafc !important;
        border-color: rgba(139, 92, 246, 0.22) !important;
    }

    /* Brand Header */
    .sidebar-brand {
        display: flex;
        align-items: center;
        gap: 10px;
        padding: 6px 6px 14px 6px;
        margin-bottom: 6px;
        border-bottom: 1px solid rgba(255, 255, 255, 0.06);
    }
    .sidebar-brand-icon {
        width: 34px;
        height: 34px;
        border-radius: 10px;
        background: linear-gradient(135deg, #8b5cf6 0%, #3b82f6 100%);
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 1.05rem;
        box-shadow: 0 4px 12px rgba(139, 92, 246, 0.4);
    }
    .sidebar-brand-text {
        font-size: 1.08rem;
        font-weight: 800;
        letter-spacing: 0.03em;
        color: #f8fafc;
    }
    .sidebar-section-title {
        font-size: 0.78rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.06em;
        color: #cbd5e1;
        margin: 10px 0 4px 2px;
        display: flex;
        align-items: center;
        gap: 6px;
    }

    /* Top Bar */
    .topbar-wrap {
        display: flex;
        justify-content: space-between;
        align-items: center;
        flex-wrap: wrap;
        gap: 12px;
        padding: 4px 2px 14px 2px;
    }
    .topbar-left {
        display: flex;
        align-items: center;
        gap: 12px;
    }
    .topbar-logo {
        width: 42px;
        height: 42px;
        border-radius: 12px;
        background: linear-gradient(135deg, rgba(139, 92, 246, 0.25), rgba(59, 130, 246, 0.2));
        border: 1px solid rgba(167, 139, 250, 0.4);
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 1.3rem;
    }
    .topbar-title {
        font-size: 1.65rem;
        font-weight: 800;
        letter-spacing: 0.02em;
        line-height: 1.1;
        color: #f8fafc;
    }
    .topbar-title span {
        background: linear-gradient(90deg, #a855f7 0%, #6366f1 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
    }
    .topbar-sub {
        font-size: 0.8rem;
        color: #94a3b8;
        margin-top: 2px;
    }
    .topbar-pills {
        display: flex;
        align-items: center;
        gap: 10px;
        flex-wrap: wrap;
    }
    .live-pill {
        display: inline-flex;
        align-items: center;
        gap: 7px;
        background: rgba(16, 185, 129, 0.12);
        border: 1px solid rgba(16, 185, 129, 0.35);
        color: #34d399;
        padding: 6px 13px;
        border-radius: 999px;
        font-size: 0.82rem;
        font-weight: 600;
    }
    .live-dot {
        width: 8px;
        height: 8px;
        border-radius: 50%;
        background: #10b981;
        box-shadow: 0 0 8px #10b981;
    }
    .user-pill {
        display: inline-flex;
        align-items: center;
        gap: 9px;
        background: rgba(20, 25, 48, 0.85);
        border: 1px solid rgba(148, 163, 184, 0.18);
        padding: 4px 12px 4px 6px;
        border-radius: 999px;
    }
    .user-avatar {
        width: 28px;
        height: 28px;
        border-radius: 50%;
        background: linear-gradient(135deg, #6366f1 0%, #8b5cf6 100%);
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 0.74rem;
        font-weight: 700;
        color: #ffffff;
    }

    /* 5 Colored KPI Cards */
    .kpi-card {
        position: relative;
        background: linear-gradient(145deg, rgba(19, 23, 46, 0.92), rgba(12, 14, 29, 0.96));
        border-radius: 14px;
        padding: 15px 16px;
        display: flex;
        align-items: center;
        gap: 14px;
        overflow: hidden;
        box-shadow: 0 8px 24px rgba(0, 0, 0, 0.35);
        transition: transform 0.15s ease, box-shadow 0.15s ease;
    }
    .kpi-card:hover {
        transform: translateY(-2px);
    }
    .kpi-purple { border: 1px solid rgba(168, 85, 247, 0.45); box-shadow: inset 0 0 24px rgba(168, 85, 247, 0.08); }
    .kpi-blue   { border: 1px solid rgba(59, 130, 246, 0.45); box-shadow: inset 0 0 24px rgba(59, 130, 246, 0.08); }
    .kpi-green  { border: 1px solid rgba(16, 185, 129, 0.45); box-shadow: inset 0 0 24px rgba(16, 185, 129, 0.08); }
    .kpi-amber  { border: 1px solid rgba(245, 158, 11, 0.45); box-shadow: inset 0 0 24px rgba(245, 158, 11, 0.08); }
    .kpi-pink   { border: 1px solid rgba(236, 72, 153, 0.45); box-shadow: inset 0 0 24px rgba(236, 72, 153, 0.08); }

    .kpi-icon {
        width: 44px;
        height: 44px;
        border-radius: 12px;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 1.25rem;
        flex-shrink: 0;
    }
    .kpi-purple .kpi-icon { background: rgba(168, 85, 247, 0.18); color: #c084fc; border: 1px solid rgba(168, 85, 247, 0.35); }
    .kpi-blue .kpi-icon   { background: rgba(59, 130, 246, 0.18); color: #60a5fa; border: 1px solid rgba(59, 130, 246, 0.35); }
    .kpi-green .kpi-icon  { background: rgba(16, 185, 129, 0.18); color: #34d399; border: 1px solid rgba(16, 185, 129, 0.35); }
    .kpi-amber .kpi-icon  { background: rgba(245, 158, 11, 0.18); color: #fbbf24; border: 1px solid rgba(245, 158, 11, 0.35); }
    .kpi-pink .kpi-icon   { background: rgba(236, 72, 153, 0.18); color: #f472b6; border: 1px solid rgba(236, 72, 153, 0.35); }

    .kpi-label {
        font-size: 0.7rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.06em;
        color: #94a3b8;
        margin-bottom: 2px;
    }
    .kpi-val {
        font-size: 1.75rem;
        font-weight: 800;
        color: #ffffff;
        line-height: 1.1;
    }
    .kpi-delta {
        font-size: 0.72rem;
        margin-top: 3px;
        font-weight: 600;
    }
    .delta-up { color: #34d399; }
    .delta-muted { color: #94a3b8; font-weight: 400; }

    /* Section Panel Containers */
    .glass-panel {
        background: rgba(14, 17, 36, 0.88);
        border: 1px solid rgba(139, 92, 246, 0.18);
        border-radius: 16px;
        padding: 14px 16px;
        box-shadow: 0 10px 30px rgba(0, 0, 0, 0.35);
    }
    .panel-header {
        display: flex;
        justify-content: space-between;
        align-items: center;
        margin-bottom: 12px;
    }
    .panel-title {
        font-size: 1.02rem;
        font-weight: 700;
        color: #f1f5f9;
        display: flex;
        align-items: center;
        gap: 8px;
    }
    .badge-green {
        background: rgba(16, 185, 129, 0.14);
        border: 1px solid rgba(16, 185, 129, 0.35);
        color: #34d399;
        padding: 3px 10px;
        border-radius: 999px;
        font-size: 0.74rem;
        font-weight: 600;
    }
    .badge-cyan {
        background: rgba(34, 211, 238, 0.14);
        border: 1px solid rgba(34, 211, 238, 0.35);
        color: #22d3ee;
        padding: 3px 10px;
        border-radius: 999px;
        font-size: 0.74rem;
        font-weight: 600;
    }
    .badge-warn {
        background: rgba(245, 158, 11, 0.14);
        border: 1px solid rgba(245, 158, 11, 0.35);
        color: #fbbf24;
        padding: 3px 10px;
        border-radius: 999px;
        font-size: 0.74rem;
        font-weight: 600;
    }
    .badge-crit {
        background: rgba(239, 68, 68, 0.16);
        border: 1px solid rgba(239, 68, 68, 0.45);
        color: #f87171;
        padding: 3px 10px;
        border-radius: 999px;
        font-size: 0.74rem;
        font-weight: 600;
    }

    /* 2x2 CCTV Camera Cards */
    .cam-card {
        position: relative;
        border-radius: 11px;
        overflow: hidden;
        border: 1px solid rgba(148, 163, 184, 0.22);
        background: #0a0d1c;
        margin-bottom: 10px;
        aspect-ratio: 16 / 9;
    }
    .cam-card img {
        width: 100%;
        height: 100%;
        object-fit: cover;
        display: block;
        filter: brightness(0.92) contrast(1.04);
    }
    .cam-placeholder {
        width: 100%;
        height: 100%;
        min-height: 145px;
        background: radial-gradient(circle at center, rgba(99, 102, 241, 0.18), #090b17);
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        color: #94a3b8;
        font-size: 0.8rem;
    }
    .cam-tag {
        position: absolute;
        top: 8px;
        left: 8px;
        background: rgba(7, 8, 20, 0.78);
        backdrop-filter: blur(6px);
        color: #f1f5f9;
        padding: 3px 9px;
        border-radius: 6px;
        font-size: 0.74rem;
        font-weight: 600;
        border: 1px solid rgba(255, 255, 255, 0.12);
    }
    .cam-live {
        position: absolute;
        top: 8px;
        right: 8px;
        background: rgba(15, 17, 30, 0.82);
        color: #f87171;
        padding: 2px 8px;
        border-radius: 6px;
        font-size: 0.68rem;
        font-weight: 700;
        letter-spacing: 0.04em;
        border: 1px solid rgba(239, 68, 68, 0.45);
    }
    .cam-time {
        position: absolute;
        bottom: 8px;
        right: 8px;
        background: rgba(7, 8, 20, 0.78);
        color: #e2e8f0;
        padding: 2px 8px;
        border-radius: 5px;
        font-size: 0.69rem;
        font-variant-numeric: tabular-nums;
    }

    /* AI Insight Rows */
    .insight-row {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 12px;
        background: rgba(21, 25, 49, 0.85);
        border: 1px solid rgba(139, 92, 246, 0.18);
        border-radius: 12px;
        padding: 12px 14px;
        margin-bottom: 10px;
    }
    .insight-left {
        display: flex;
        align-items: center;
        gap: 12px;
    }
    .insight-ico {
        width: 38px;
        height: 38px;
        border-radius: 10px;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 1.05rem;
        flex-shrink: 0;
    }
    .insight-title {
        font-size: 0.9rem;
        font-weight: 600;
        color: #f8fafc;
    }
    .insight-sub {
        font-size: 0.78rem;
        color: #94a3b8;
        margin-top: 2px;
    }

    /* Bottom Sales Summary Mini Cards */
    .sales-mini {
        background: rgba(20, 24, 48, 0.88);
        border: 1px solid rgba(139, 92, 246, 0.18);
        border-radius: 12px;
        padding: 10px 12px;
        display: flex;
        align-items: center;
        gap: 10px;
    }
    .sales-mini-ico {
        width: 36px;
        height: 36px;
        border-radius: 9px;
        background: rgba(139, 92, 246, 0.15);
        border: 1px solid rgba(139, 92, 246, 0.3);
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 1rem;
    }
    .sales-mini-label {
        font-size: 0.72rem;
        color: #94a3b8;
    }
    .sales-mini-val {
        font-size: 1.05rem;
        font-weight: 800;
        color: #f8fafc;
    }

    /* Sidebar System Health Bottom Pill */
    .health-pill {
        margin-top: 12px;
        background: rgba(16, 185, 129, 0.10);
        border: 1px solid rgba(16, 185, 129, 0.35);
        border-radius: 10px;
        padding: 8px 12px;
        font-size: 0.8rem;
        font-weight: 600;
        color: #34d399;
        display: flex;
        align-items: center;
        gap: 8px;
    }
    .health-pill-off {
        background: rgba(239, 68, 68, 0.12);
        border-color: rgba(239, 68, 68, 0.4);
        color: #f87171;
    }

    /* Clean Streamlit widget polish */
    div[data-testid="stFileUploaderDropzone"] {
        background: rgba(19, 23, 46, 0.75) !important;
        border: 1px dashed rgba(139, 92, 246, 0.45) !important;
        border-radius: 10px !important;
    }
    div[data-baseweb="select"] > div {
        background-color: rgba(19, 23, 46, 0.9) !important;
        border-color: rgba(139, 92, 246, 0.25) !important;
        border-radius: 9px !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# ------------------------------------------------------------------------------
# Session State & Sidebar Navigation
# ------------------------------------------------------------------------------
if "active_page" not in st.session_state:
    st.session_state["active_page"] = "Overview"
if "session_upload_id" not in st.session_state:
    st.session_state["session_upload_id"] = uuid.uuid4().hex[:8]

NAV_ITEMS = [
    ("Overview", "🏠"),
    ("Live CCTV", "📹"),
    ("Store Analytics", "📊"),
    ("Customer Tracking", "👥"),
    ("Transactions", "💳"),
    ("Reports", "📄"),
    ("Settings", "⚙️"),
]

with st.sidebar:
    st.markdown(
        """
        <div class='sidebar-brand'>
            <div class='sidebar-brand-icon'>🛒</div>
            <div class='sidebar-brand-text'>METRO RETAIL CO.</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    for page_name, icon in NAV_ITEMS:
        btn_type = "primary" if st.session_state["active_page"] == page_name else "secondary"
        if st.button(f"{icon}  {page_name}", key=f"nav_{page_name}", use_container_width=True, type=btn_type):
            st.session_state["active_page"] = page_name
            st.rerun()

    st.markdown("<div class='sidebar-section-title'>⚙️ Configuration</div>", unsafe_allow_html=True)
    selected_store = st.selectbox(
        "Store Selection",
        [f"Metro Flagship Store (ID: {STORE_ID[:8]})"],
        index=0,
    )
    autorefresh = st.toggle("Enable Live Refresh (5s)", value=True)

    st.markdown("<div class='sidebar-section-title'>📤 Upload Resources</div>", unsafe_allow_html=True)
    uploaded_file = st.file_uploader(
        "Upload Video (.mp4), Layout (.json), or Transactions (.csv)",
        type=["mp4", "json", "csv"],
        help="Max 500MB per file • MP4, JSON, CSV",
    )

    uploaded_video_path = st.session_state.get("uploaded_video_path")
    if uploaded_video_path and not os.path.exists(uploaded_video_path):
        uploaded_video_path = None
        st.session_state["uploaded_video_path"] = None

    if uploaded_file is not None:
        upload_sig = f"{uploaded_file.name}:{uploaded_file.size}"
        if st.session_state.get("last_upload_sig") != upload_sig:
            st.session_state["last_upload_sig"] = upload_sig
            if uploaded_file.name.lower().endswith(".mp4"):
                upload_dir = os.path.join(PROJECT_ROOT, "videos", "uploads")
                os.makedirs(upload_dir, exist_ok=True)
                uploaded_video_path = os.path.join(
                    upload_dir, f"uploaded_{st.session_state['session_upload_id']}.mp4"
                )
                with open(uploaded_video_path, "wb") as f:
                    f.write(uploaded_file.getbuffer())
                with st.spinner("Optimizing video for smooth playback..."):
                    get_playable_video(uploaded_video_path)
                st.session_state["uploaded_video_path"] = uploaded_video_path
                st.session_state["uploaded_video_name"] = uploaded_file.name
                st.sidebar.success(f"🎥 Ready to play: {uploaded_file.name}")
            elif uploaded_file.name.lower().endswith(".json"):
                custom_layout_path = os.path.join(PROJECT_ROOT, "store_layout_uploaded.json")
                with open(custom_layout_path, "wb") as f:
                    f.write(uploaded_file.getbuffer())
                st.sidebar.success("⚙️ Layout JSON updated!")
            elif uploaded_file.name.lower().endswith(".csv"):
                custom_transactions_path = settings.POS_TRANSACTIONS_PATH
                with open(custom_transactions_path, "wb") as f:
                    f.write(uploaded_file.getbuffer())
                st.sidebar.success("📊 POS Transactions CSV updated!")

    # Health Status in Sidebar
    health = fetch_api("/health", timeout=4)
    db_ok = bool(health.get("database_connected"))
    if db_ok:
        st.markdown(
            "<div class='health-pill'><span class='live-dot'></span> System Health: Operational</div>",
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            "<div class='health-pill health-pill-off'>🔴 System Health: API Offline</div>",
            unsafe_allow_html=True,
        )

# ------------------------------------------------------------------------------
# Camera & Layout Definitions
# ------------------------------------------------------------------------------
CAMERAS = [
    {
        "label": "Cam 01 – Entrance",
        "menu": "Entry Camera (CAM 3)",
        "camera_id": "c1f8a2b3-e5d4-4a6c-9c7f-0b1a2c3d4e5f",
        "path": os.path.join(VIDEO_DIR, "CAM 3.mp4"),
    },
    {
        "label": "Cam 02 – Aisle A (Floor)",
        "menu": "Store Floor Camera (CAM 1)",
        "camera_id": "c2f8a2b3-e5d4-4a6c-9c7f-0b1a2c3d4e6f",
        "path": os.path.join(VIDEO_DIR, "CAM 1.mp4"),
    },
    {
        "label": "Cam 03 – Checkout",
        "menu": "Billing Camera (CAM 2)",
        "camera_id": "c3f8a2b3-e5d4-4a6c-9c7f-0b1a2c3d4e7f",
        "path": os.path.join(VIDEO_DIR, "CAM 2.mp4"),
    },
    {
        "label": "Cam 04 – Aisle B (Promo)",
        "menu": "Promo Zone Camera (CAM 4)",
        "camera_id": "c4f8a2b3-e5d4-4a6c-9c7f-0b1a2c3d4e8f",
        "path": os.path.join(VIDEO_DIR, "CAM 4.mp4"),
    },
    {
        "label": "Cam 05 – Exit",
        "menu": "Exit Camera (CAM 5)",
        "camera_id": "c5f8a2b3-e5d4-4a6c-9c7f-0b1a2c3d4e9f",
        "path": os.path.join(VIDEO_DIR, "CAM 5.mp4"),
    },
]

# ------------------------------------------------------------------------------
# Top Header Bar
# ------------------------------------------------------------------------------
hdr_left, hdr_right = st.columns([6.2, 3.8], vertical_alignment="center")
with hdr_left:
    st.markdown(
        """
        <div class='topbar-wrap'>
            <div class='topbar-left'>
                <div class='topbar-logo'>🏪</div>
                <div>
                    <div class='topbar-title'>METRO <span>RETAIL CO.</span></div>
                    <div class='topbar-sub'>Real-Time Computer Vision Store Intelligence Pipeline (CCTV-to-Insights)</div>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

with hdr_right:
    c_live, c_date, c_user = st.columns([1.2, 2.3, 1.9], vertical_alignment="center")
    with c_live:
        pill_html = (
            "<div class='live-pill'><span class='live-dot'></span> Live</div>"
            if db_ok
            else "<div class='live-pill' style='color:#f87171;border-color:rgba(239,68,68,0.4);background:rgba(239,68,68,0.12);'>● Offline</div>"
        )
        st.markdown(pill_html, unsafe_allow_html=True)
    with c_date:
        date_preset = st.selectbox(
            "Timeframe",
            ["Last 24 Hours", "Last 7 Days", "Last 14 Days", "All History"],
            index=1,
            label_visibility="collapsed",
        )
    with c_user:
        st.markdown(
            """
            <div class='user-pill'>
                <div class='user-avatar'>SZ</div>
                <div>
                    <div style='font-size:0.78rem;font-weight:700;color:#f8fafc;line-height:1.1;'>Sujal Zade</div>
                    <div style='font-size:0.66rem;color:#94a3b8;'>Admin</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def get_time_params(preset: str) -> dict:
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if preset == "Last 24 Hours":
        start = now - timedelta(days=1)
    elif preset == "Last 7 Days":
        start = now - timedelta(days=7)
    elif preset == "Last 14 Days":
        start = now - timedelta(days=14)
    else:
        start = now - timedelta(days=365)
    return {"start_time": start.isoformat(), "end_time": (now + timedelta(minutes=5)).isoformat()}


time_params = get_time_params(date_preset)


# ------------------------------------------------------------------------------
# Helper: Reusable Visualizations
# ------------------------------------------------------------------------------
def build_spatial_heatmap_figure(heatmap_zones: list) -> go.Figure:
    """Renders a dark architectural store blueprint overlaid with smooth footfall intensity."""
    weight_map = {z["zone"]: z["visit_count"] for z in heatmap_zones} if heatmap_zones else {}

    # 60x36 grid for smooth thermal Gaussian floorplan heatmap
    nx, ny = 60, 36
    xs = np.linspace(0, 100, nx)
    ys = np.linspace(0, 60, ny)
    X, Y = np.meshgrid(xs, ys)
    Z = np.zeros_like(X, dtype=float)

    # Map store zones onto blueprint coordinates (x in 0..100, y in 0..60)
    zone_hotspots = [
        ("Apparel Zone", 24, 22, 11.0, max(weight_map.get("Apparel Zone", 8), 2)),
        ("Cosmetics Zone", 24, 45, 10.5, max(weight_map.get("Cosmetics Zone", 7), 2)),
        ("Footwear Zone", 50, 38, 9.5, max(weight_map.get("Footwear Zone", 5), 2)),
        ("Billing Queue Zone", 72, 24, 9.0, max(weight_map.get("Billing Queue Zone", 6), 2)),
        ("Billing Desk", 82, 17, 7.5, max(weight_map.get("Billing Desk", 4), 1)),
    ]

    for _, cx, cy, sigma, w in zone_hotspots:
        Z += w * np.exp(-(((X - cx) ** 2 + (Y - cy) ** 2) / (2 * sigma ** 2)))

    colorscale = [
        [0.0, "rgba(10, 14, 34, 0.0)"],
        [0.18, "rgba(37, 99, 235, 0.45)"],
        [0.42, "rgba(6, 182, 212, 0.72)"],
        [0.65, "rgba(34, 197, 94, 0.85)"],
        [0.82, "rgba(250, 204, 21, 0.92)"],
        [1.0, "rgba(239, 68, 68, 0.96)"],
    ]

    fig = go.Figure()
    fig.add_trace(
        go.Heatmap(
            x=xs,
            y=ys,
            z=Z,
            colorscale=colorscale,
            zsmooth="best",
            showscale=True,
            colorbar=dict(
                title=dict(text="Footfall<br>Intensity", font=dict(color="#cbd5e1", size=11)),
                tickvals=[float(Z.min() + 0.1 * (Z.max() - Z.min())), float((Z.min() + Z.max()) / 2), float(Z.max() * 0.92)],
                ticktext=["Low", "Medium", "High"],
                tickfont=dict(color="#94a3b8", size=10),
                thickness=12,
                len=0.85,
            ),
            hovertemplate="Intensity: %{z:.1f}<extra></extra>",
        )
    )

    # Architectural Floorplan Zone Outlines
    rooms = [
        (4, 34, 40, 56, "Cosmetics / Beauty"),
        (4, 8, 40, 30, "Apparel Zone"),
        (44, 26, 62, 56, "Footwear & Promo"),
        (66, 8, 96, 30, "Checkout & Queue"),
        (66, 34, 96, 56, "FMCG / Display"),
    ]
    for x0, y0, x1, y1, label in rooms:
        fig.add_shape(
            type="rect",
            x0=x0,
            y0=y0,
            x1=x1,
            y1=y1,
            line=dict(color="rgba(167, 139, 250, 0.42)", width=1.4),
            fillcolor="rgba(15, 23, 42, 0.15)",
        )
        fig.add_annotation(
            x=(x0 + x1) / 2,
            y=(y0 + y1) / 2 + 6,
            text=label,
            showarrow=False,
            font=dict(color="#e2e8f0", size=11, family="Inter"),
            bgcolor="rgba(7, 8, 20, 0.55)",
            borderpad=3,
        )

    fig.add_annotation(
        x=50,
        y=3.2,
        text="▲ Entrance",
        showarrow=False,
        font=dict(color="#cbd5e1", size=11, family="Inter"),
    )

    fig.update_layout(
        height=295,
        margin=dict(l=6, r=6, t=8, b=6),
        paper_bgcolor="rgba(10, 13, 30, 0.4)",
        plot_bgcolor="#090c1d",
        xaxis=dict(range=[0, 100], showgrid=False, zeroline=False, showticklabels=False),
        yaxis=dict(range=[0, 60], showgrid=False, zeroline=False, showticklabels=False),
    )
    return fig


def build_traffic_sales_figure(series: list) -> go.Figure:
    """Dual-axis smooth spline chart matching Store Traffic & Sales."""
    if not series:
        series = [
            {"label": h, "visitors": 0, "sales": 0}
            for h in ["8 AM", "10 AM", "12 PM", "2 PM", "4 PM", "6 PM", "8 PM"]
        ]
    df = pd.DataFrame(series)

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=df["label"],
            y=df["visitors"],
            name="Visitors",
            mode="lines+markers",
            line=dict(color="#a855f7", width=3, shape="spline"),
            marker=dict(size=6, color="#c084fc"),
            fill="tozeroy",
            fillcolor="rgba(168, 85, 247, 0.14)",
            yaxis="y1",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=df["label"],
            y=df["sales"],
            name="Sales (₹)",
            mode="lines+markers",
            line=dict(color="#22d3ee", width=2.8, shape="spline"),
            marker=dict(size=6, color="#67e8f9"),
            fill="tozeroy",
            fillcolor="rgba(34, 211, 238, 0.10)",
            yaxis="y2",
        )
    )
    fig.update_layout(
        height=230,
        margin=dict(l=8, r=8, t=10, b=8),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#94a3b8", size=11),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1.0,
            font=dict(color="#cbd5e1", size=11),
        ),
        xaxis=dict(showgrid=False, tickfont=dict(color="#94a3b8", size=10)),
        yaxis=dict(
            title="",
            gridcolor="rgba(148, 163, 184, 0.08)",
            zeroline=False,
            tickfont=dict(color="#c084fc", size=10),
        ),
        yaxis2=dict(
            title="",
            overlaying="y",
            side="right",
            showgrid=False,
            zeroline=False,
            tickprefix="₹",
            tickfont=dict(color="#22d3ee", size=10),
        ),
        hovermode="x unified",
    )
    return fig


def render_cv_player_and_detector(selected_cam_menu: str):
    """Interactive video player + real-time YOLOv8 bounding box detector."""
    cam_lookup = {c["menu"]: c for c in CAMERAS}
    if uploaded_video_path:
        up_name = st.session_state.get("uploaded_video_name", "Custom Clip")
        cam_lookup[f"Uploaded Video Feed ({up_name})"] = {
            "label": f"Custom – {up_name}",
            "menu": f"Uploaded Video Feed ({up_name})",
            "camera_id": "c6f8a2b3-e5d4-4a6c-9c7f-0b1a2c3d4e10f",
            "path": uploaded_video_path,
        }

    cam_info = cam_lookup.get(selected_cam_menu, CAMERAS[0])
    selected_video_path = cam_info["path"]
    active_camera_id = cam_info["camera_id"]

    st.markdown(
        """
        <div style='display:flex;gap:20px;align-items:center;margin:4px 0 10px 0;font-size:0.86rem;font-weight:700;'>
            <span style='color:#ef4444;'>🟥 STAFF MEMBER (Solid Black Uniform)</span>
            <span style='color:#10b981;'>🟩 REGISTERED CUSTOMER</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    run_cv = st.checkbox(
        "💻 Run Real-Time Computer Vision Detection (Draw Bounding Boxes & Emit Live Events)",
        key="run_cv_checkbox",
    )

    if run_cv:
        if not os.path.exists(selected_video_path):
            st.warning(
                f"Video file not found at `{selected_video_path}`. Upload a `.mp4` clip in the left sidebar (**Upload Resources**)."
            )
            return

        try:
            import cv2  # type: ignore

            cv2_available = True
        except ImportError:
            cv2_available = False
            st.warning(
                "OpenCV (`cv2`) is not installed in this lightweight cloud runtime. Use local setup (`pip install -r requirements.txt`) for live YOLOv8 inference."
            )

        if cv2_available:
            custom_layout_path = os.path.join(PROJECT_ROOT, "store_layout_uploaded.json")
            active_layout = (
                custom_layout_path if os.path.exists(custom_layout_path) else settings.LAYOUT_FILE_PATH
            )
            tracker = get_yolo_tracker(layout_path=active_layout)
            if tracker:
                from app.cv_pipeline.event_emitter import EventEmitter  # type: ignore

                emitter = EventEmitter(api_url=f"{API_BASE_URL}/events/ingest")
                cap = cv2.VideoCapture(selected_video_path)
                frame_placeholder = st.empty()
                stats_placeholder = st.empty()
                stop_cv = st.button("⏹ Stop Processing Feed & Update Analytics", type="primary")

                frame_count = 0
                processed_frames = 0
                while cap.isOpened() and not stop_cv:
                    ret, frame = cap.read()
                    if not ret:
                        break
                    frame_count += 1
                    if frame_count % 4 != 0:
                        continue

                    processed_frames += 1
                    frame_resized = cv2.resize(frame, (1920, 1080))
                    detections = tracker.process_frame(frame_resized, camera_id=active_camera_id)
                    emitter.update_tracks(detections, camera_id=active_camera_id, store_id=STORE_ID)

                    staff_cnt = sum(1 for d in detections if d["is_staff"])
                    cust_cnt = len(detections) - staff_cnt

                    for det in detections:
                        x1, y1, x2, y2 = det["bbox"]
                        track_id = det["tracker_id"]
                        zone = det["zone_name"] or "Store Floor"
                        is_staff = det["is_staff"]
                        staff_id = det.get("staff_id")
                        box_color = (0, 0, 255) if is_staff else (0, 255, 0)
                        cv2.rectangle(frame_resized, (int(x1), int(y1)), (int(x2), int(y2)), box_color, 3)
                        display_id = staff_id if (is_staff and staff_id) else f"CUSTOMER #{track_id}"
                        cv2.putText(
                            frame_resized,
                            f"{display_id} ({zone})",
                            (int(x1), max(25, int(y1) - 12)),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.8,
                            box_color,
                            2,
                        )

                    ok, jpg_buf = cv2.imencode(
                        ".jpg",
                        cv2.resize(frame_resized, (854, 480)),
                        [int(cv2.IMWRITE_JPEG_QUALITY), 75],
                    )
                    if ok:
                        frame_placeholder.image(jpg_buf.tobytes(), width="stretch")
                    stats_placeholder.caption(
                        f"Processed Frames: **{processed_frames}** | Active Customers: **{cust_cnt}** | Staff Detected: **{staff_cnt}**"
                    )

                cap.release()
                try:
                    cv2.destroyAllWindows()
                except Exception:
                    pass
                st.session_state["run_cv_checkbox"] = False
                st.session_state["cv_success_msg"] = "✅ Video processing completed! Dashboard analytics updated."
                st.rerun()
    else:
        if os.path.exists(selected_video_path):
            playable_path = get_playable_video(selected_video_path)
            st.video(playable_path, format="video/mp4", autoplay=True, loop=True, muted=True)
        else:
            st.info(
                f"No CCTV clip found at `{selected_video_path}`. Upload a `.mp4` clip in the left sidebar (**Upload Resources**)."
            )


# ------------------------------------------------------------------------------
# PAGE 1: OVERVIEW (Executive Cockpit Matching Reference Design)
# ------------------------------------------------------------------------------
def render_overview_page():
    # Keep auto-refresh fragments strictly separate from video players so videos never reset!
    refresh_interval = 5 if autorefresh else None

    @st.fragment(run_every=refresh_interval)
    def live_kpi_strip():
        metrics_resp = fetch_store_data("metrics", time_params)
        metrics = metrics_resp.get("metrics") or {
            "live_visitor_count": 0,
            "unique_visitors": 0,
            "conversion_rate": 0.0,
            "average_dwell_time_seconds": 0.0,
            "average_queue_dwell_seconds": 0.0,
            "abandonment_rate": 0.0,
        }

        conv_pct = round(metrics.get("conversion_rate", 0.0) * 100, 1)
        dwell_min = round(metrics.get("average_dwell_time_seconds", 0.0) / 60.0, 1)
        abandon_pct = round(metrics.get("abandonment_rate", 0.0) * 100, 1)
        live_cnt = int(metrics.get("live_visitor_count", 0))
        unique_cnt = int(metrics.get("unique_visitors", 0))

        k1, k2, k3, k4, k5 = st.columns(5)
        with k1:
            st.markdown(
                f"""
                <div class='kpi-card kpi-purple'>
                    <div class='kpi-icon'>👥</div>
                    <div>
                        <div class='kpi-label'>Live Shoppers</div>
                        <div class='kpi-val'>{live_cnt}</div>
                        <div class='kpi-delta'><span class='delta-up'>● Active</span> <span class='delta-muted'>in store now</span></div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with k2:
            st.markdown(
                f"""
                <div class='kpi-card kpi-blue'>
                    <div class='kpi-icon'>👤</div>
                    <div>
                        <div class='kpi-label'>Unique Visitors</div>
                        <div class='kpi-val'>{unique_cnt}</div>
                        <div class='kpi-delta'><span class='delta-up'>↑ Excl. Staff</span> <span class='delta-muted'>tracked sessions</span></div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with k3:
            st.markdown(
                f"""
                <div class='kpi-card kpi-green'>
                    <div class='kpi-icon'>🛒</div>
                    <div>
                        <div class='kpi-label'>Conversion Rate</div>
                        <div class='kpi-val'>{conv_pct}%</div>
                        <div class='kpi-delta'><span class='delta-up'>POS Matched</span> <span class='delta-muted'>checkouts</span></div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with k4:
            st.markdown(
                f"""
                <div class='kpi-card kpi-amber'>
                    <div class='kpi-icon'>⏱️</div>
                    <div>
                        <div class='kpi-label'>Avg Dwell Time</div>
                        <div class='kpi-val'>{dwell_min} min</div>
                        <div class='kpi-delta'><span class='delta-up'>Store-wide</span> <span class='delta-muted'>session avg</span></div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with k5:
            st.markdown(
                f"""
                <div class='kpi-card kpi-pink'>
                    <div class='kpi-icon'>🚶</div>
                    <div>
                        <div class='kpi-label'>Queue Abandon Rate</div>
                        <div class='kpi-val'>{abandon_pct}%</div>
                        <div class='kpi-delta'><span class='delta-up'>Billing Queue</span> <span class='delta-muted'>drop-offs</span></div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    live_kpi_strip()
    st.markdown("<div style='height:12px;'></div>", unsafe_allow_html=True)

    # --- Row 2: Live CCTV Video Monitor (Left - static outside refresh!) + AI Insights (Right - live fragment) ---
    col_cctv, col_ai = st.columns([1.72, 1.0], gap="medium")

    with col_cctv:
        active_cam_count = sum(1 for c in CAMERAS if os.path.exists(c["path"]))
        if uploaded_video_path:
            active_cam_count += 1

        hdr_c1, hdr_c2 = st.columns([4.2, 2.8], vertical_alignment="center")
        with hdr_c1:
            st.markdown(
                "<div class='panel-title'>📹 Live CCTV Video Monitor</div>",
                unsafe_allow_html=True,
            )
        with hdr_c2:
            st.markdown(
                f"<div style='display:flex;gap:8px;justify-content:flex-end;align-items:center;'>"
                f"<span class='badge-green'>● {active_cam_count} Cameras Live</span>"
                f"<span class='badge-cyan'>AI Player</span>"
                f"</div>",
                unsafe_allow_html=True,
            )

        cam_options = [c["menu"] for c in CAMERAS]
        if uploaded_video_path:
            up_name = st.session_state.get("uploaded_video_name", "Custom Clip")
            cam_options.insert(0, f"Uploaded Video Feed ({up_name})")
        chosen_cam = st.selectbox("Select Camera Feed", cam_options, key="overview_cam_select")
        render_cv_player_and_detector(chosen_cam)

    with col_ai:
        @st.fragment(run_every=refresh_interval)
        def live_ai_insights():
            metrics_resp = fetch_store_data("metrics", time_params)
            funnel_resp = fetch_store_data("funnel", time_params)
            heatmap_resp = fetch_store_data("heatmap", time_params)
            anomalies_resp = fetch_store_data("anomalies")

            metrics = metrics_resp.get("metrics") or {}
            funnel_stages = funnel_resp.get("funnel") or []
            heatmap_zones = heatmap_resp.get("heatmap") or []
            anomalies = anomalies_resp.get("anomalies") or []

            st.markdown(
                """
                <div class='panel-header'>
                    <div class='panel-title'>✨ AI Insights</div>
                    <span class='badge-cyan'>Real-Time</span>
                </div>
                """,
                unsafe_allow_html=True,
            )

            if heatmap_zones:
                top_zone = max(heatmap_zones, key=lambda z: z.get("visit_count", 0))
                avg_visits = max(1.0, sum(z.get("visit_count", 0) for z in heatmap_zones) / len(heatmap_zones))
                pct_above = round(((top_zone.get("visit_count", 0) - avg_visits) / avg_visits) * 100)
                top_zone_name = top_zone["zone"]
                top_zone_sub = f"{top_zone_name} ({'+' if pct_above >= 0 else ''}{pct_above}% vs. avg • {top_zone.get('visit_count', 0)} visits)"

                longest_zone = max(heatmap_zones, key=lambda z: z.get("avg_dwell_seconds", 0.0))
                longest_min = round(longest_zone.get("avg_dwell_seconds", 0.0) / 60.0, 1)
                dwell_sub = f"{longest_zone['zone']} ({longest_min} min avg)"
            else:
                top_zone_sub = "Apparel Zone (waiting for events)"
                dwell_sub = "Cosmetics Zone (0.0 min avg)"

            browsing_cnt = funnel_stages[1]["count"] if len(funnel_stages) > 1 else 0
            queue_cnt = funnel_stages[2]["count"] if len(funnel_stages) > 2 else 0
            drop_cnt = max(0, browsing_cnt - queue_cnt)
            opp_sub = f"Browsers not queued: {drop_cnt} (engage floor staff)"

            has_crit = any(a.get("severity") == "critical" for a in anomalies)
            has_warn = any(a.get("severity") == "warning" for a in anomalies)
            q_wait_min = round(metrics.get("average_queue_dwell_seconds", 0.0) / 60.0, 1)
            if has_crit:
                q_badge = "<span class='badge-crit'>Critical</span>"
            elif has_warn:
                q_badge = "<span class='badge-warn'>Warning</span>"
            else:
                q_badge = "<span class='badge-green'>Normal</span>"
            q_sub = f"{len(anomalies)} active alert(s) • Avg wait: {q_wait_min} min"

            st.markdown(
                f"""
                <div class='insight-row'>
                    <div class='insight-left'>
                        <div class='insight-ico' style='background:rgba(168,85,247,0.18);color:#c084fc;'>👥</div>
                        <div>
                            <div class='insight-title'>High Footfall Zone</div>
                            <div class='insight-sub'>{top_zone_sub}</div>
                        </div>
                    </div>
                    <div style='color:#64748b;font-weight:700;'>›</div>
                </div>
                <div class='insight-row'>
                    <div class='insight-left'>
                        <div class='insight-ico' style='background:rgba(245,158,11,0.18);color:#fbbf24;'>🕒</div>
                        <div>
                            <div class='insight-title'>Long Dwell Time</div>
                            <div class='insight-sub'>{dwell_sub}</div>
                        </div>
                    </div>
                    <div style='color:#64748b;font-weight:700;'>›</div>
                </div>
                <div class='insight-row'>
                    <div class='insight-left'>
                        <div class='insight-ico' style='background:rgba(59,130,246,0.18);color:#60a5fa;'>🛒</div>
                        <div>
                            <div class='insight-title'>Conversion Opportunity</div>
                            <div class='insight-sub'>{opp_sub}</div>
                        </div>
                    </div>
                    <div style='color:#64748b;font-weight:700;'>›</div>
                </div>
                <div class='insight-row'>
                    <div class='insight-left'>
                        <div class='insight-ico' style='background:rgba(16,185,129,0.18);color:#34d399;'>🧾</div>
                        <div>
                            <div class='insight-title'>Queue Status</div>
                            <div class='insight-sub'>{q_sub}</div>
                        </div>
                    </div>
                    {q_badge}
                </div>
                """,
                unsafe_allow_html=True,
            )

            if anomalies:
                top_anom = anomalies[0]
                sev_color = "#f87171" if top_anom["severity"] == "critical" else "#fbbf24"
                st.markdown(
                    f"""
                    <div style='margin-top:6px;padding:10px 12px;border-radius:10px;background:rgba(245,158,11,0.08);border-left:3px solid {sev_color};font-size:0.78rem;color:#e2e8f0;'>
                        <strong style='color:{sev_color};'>{top_anom["anomaly_type"]}:</strong> {top_anom["message"]}
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

        live_ai_insights()

    st.markdown("<div style='height:12px;'></div>", unsafe_allow_html=True)

    # --- Row 3: Store Traffic & Sales + Customer Movement Heatmap (live fragment) ---
    @st.fragment(run_every=refresh_interval)
    def live_bottom_charts():
        traffic_resp = fetch_store_data("traffic-sales", time_params)
        heatmap_resp = fetch_store_data("heatmap", time_params)
        funnel_resp = fetch_store_data("funnel", time_params)

        heatmap_zones = heatmap_resp.get("heatmap") or []
        funnel_stages = funnel_resp.get("funnel") or []

        col_sales, col_heat = st.columns([1.35, 1.0], gap="medium")

        with col_sales:
            st.markdown(
                """
                <div class='panel-header'>
                    <div class='panel-title'>📈 Store Traffic &amp; Sales</div>
                    <span style='font-size:0.76rem;color:#94a3b8;'>Hourly Visitors vs. POS Revenue</span>
                </div>
                """,
                unsafe_allow_html=True,
            )
            series = traffic_resp.get("series") or []
            st.plotly_chart(build_traffic_sales_figure(series), use_container_width=True, key="overview_traffic_sales")

            total_sales = float(traffic_resp.get("total_sales", 0.0))
            tx_count = int(traffic_resp.get("transaction_count", 0))
            avg_basket = float(traffic_resp.get("avg_basket_size", 0.0))

            s1, s2, s3 = st.columns(3)
            with s1:
                st.markdown(
                    f"""
                    <div class='sales-mini'>
                        <div class='sales-mini-ico'>🛍️</div>
                        <div>
                            <div class='sales-mini-label'>Total Sales</div>
                            <div class='sales-mini-val'>{format_inr(total_sales, 2 if total_sales < 10000 else 0)}</div>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            with s2:
                st.markdown(
                    f"""
                    <div class='sales-mini'>
                        <div class='sales-mini-ico'>🧾</div>
                        <div>
                            <div class='sales-mini-label'>Transactions</div>
                            <div class='sales-mini-val'>{tx_count:,}</div>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            with s3:
                st.markdown(
                    f"""
                    <div class='sales-mini'>
                        <div class='sales-mini-ico'>🧺</div>
                        <div>
                            <div class='sales-mini-label'>Avg. Basket Size</div>
                            <div class='sales-mini-val'>{format_inr(avg_basket, 2)}</div>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

        with col_heat:
            hc1, hc2 = st.columns([2.4, 1.2], vertical_alignment="center")
            with hc1:
                st.markdown(
                    "<div class='panel-title'>🗺️ Customer Movement Heatmap</div>",
                    unsafe_allow_html=True,
                )
            with hc2:
                heat_mode = st.selectbox(
                    "Map View",
                    ["Store Layout", "Zone Bar", "Funnel"],
                    label_visibility="collapsed",
                )

            if heat_mode == "Store Layout":
                st.plotly_chart(build_spatial_heatmap_figure(heatmap_zones), use_container_width=True, key="overview_heatmap")
            elif heat_mode == "Zone Bar":
                df_h = pd.DataFrame(heatmap_zones) if heatmap_zones else pd.DataFrame([{"zone": "No Data", "visit_count": 0, "avg_dwell_seconds": 0}])
                fig_b = px.bar(
                    df_h,
                    x="zone",
                    y="visit_count",
                    color="avg_dwell_seconds",
                    color_continuous_scale="Purples",
                )
                fig_b.update_layout(
                    height=295,
                    margin=dict(l=6, r=6, t=10, b=6),
                    paper_bgcolor="rgba(0,0,0,0)",
                    plot_bgcolor="rgba(0,0,0,0)",
                    font_color="#cbd5e1",
                )
                st.plotly_chart(fig_b, use_container_width=True, key="overview_zone_bar")
            else:
                df_f = pd.DataFrame(funnel_stages) if funnel_stages else pd.DataFrame([{"stage": "Entry", "count": 0}])
                fig_f = px.funnel(
                    df_f,
                    y="stage",
                    x="count",
                    color="stage",
                    color_discrete_sequence=["#8b5cf6", "#6366f1", "#3b82f6", "#10b981"],
                )
                fig_f.update_layout(
                    height=295,
                    margin=dict(l=6, r=6, t=10, b=6),
                    paper_bgcolor="rgba(0,0,0,0)",
                    plot_bgcolor="rgba(0,0,0,0)",
                    font_color="#cbd5e1",
                    showlegend=False,
                )
                st.plotly_chart(fig_f, use_container_width=True, key="overview_funnel")

    live_bottom_charts()


# ------------------------------------------------------------------------------
# PAGE 2: LIVE CCTV
# ------------------------------------------------------------------------------
def render_live_cctv_page():
    st.markdown("### 📹 Live CCTV Monitoring & Real-Time YOLOv8 Detection")
    if st.session_state.get("cv_success_msg"):
        st.success(st.session_state["cv_success_msg"])
        st.session_state["cv_success_msg"] = ""

    cam_options = [c["menu"] for c in CAMERAS]
    if uploaded_video_path:
        up_name = st.session_state.get("uploaded_video_name", "Custom Clip")
        cam_options.insert(0, f"Uploaded Video Feed ({up_name})")

    col_sel, col_info = st.columns([2, 3], vertical_alignment="center")
    with col_sel:
        selected_cam = st.selectbox("Choose Camera or Uploaded Footage", cam_options)
    with col_info:
        st.caption(
            "Upload any `.mp4` clip from the left sidebar to test custom store footage with real-time YOLOv8 person tracking, ByteTrack IDs, and staff uniform filtering."
        )

    render_cv_player_and_detector(selected_cam)


# ------------------------------------------------------------------------------
# PAGE 3: STORE ANALYTICS
# ------------------------------------------------------------------------------
def render_store_analytics_page():
    st.markdown("### 📊 Deep Store Analytics & Operational Anomalies")
    funnel_resp = fetch_store_data("funnel", time_params)
    heatmap_resp = fetch_store_data("heatmap", time_params)
    anomalies_resp = fetch_store_data("anomalies")

    col_l, col_r = st.columns([1.2, 1.0], gap="medium")
    with col_l:
        stages = funnel_resp.get("funnel", [])
        if stages:
            df_funnel = pd.DataFrame(stages)
            fig_f = px.funnel(
                df_funnel,
                y="stage",
                x="count",
                color="stage",
                title="Customer Conversion Funnel",
                color_discrete_sequence=["#a855f7", "#6366f1", "#3b82f6", "#10b981"],
            )
            fig_f.update_layout(
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                font_color="#e2e8f0",
                showlegend=False,
            )
            st.plotly_chart(fig_f, use_container_width=True)

        zones = heatmap_resp.get("heatmap", [])
        if zones:
            df_z = pd.DataFrame(zones)
            fig_bar = px.bar(
                df_z,
                x="zone",
                y="visit_count",
                color="avg_dwell_seconds",
                color_continuous_scale="Viridis",
                title="Zone Footfalls & Average Dwell Times",
            )
            fig_bar.update_layout(
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                font_color="#e2e8f0",
            )
            st.plotly_chart(fig_bar, use_container_width=True)

    with col_r:
        st.markdown("#### 🚨 Active Operational Anomalies")
        anomalies = anomalies_resp.get("anomalies", [])
        if anomalies:
            for anom in anomalies:
                sev = anom.get("severity", "warning")
                badge = "🔴 CRITICAL" if sev == "critical" else "🟡 WARNING"
                border = "#ef4444" if sev == "critical" else "#f59e0b"
                st.markdown(
                    f"""
                    <div style='background:rgba(20,24,48,0.9);border-left:4px solid {border};border-radius:8px;padding:12px 14px;margin-bottom:10px;'>
                        <div style='font-weight:700;font-size:0.9rem;'>{badge} — {anom["anomaly_type"]}</div>
                        <div style='font-size:0.85rem;color:#cbd5e1;margin-top:4px;'>{anom["message"]}</div>
                        <div style='font-size:0.72rem;color:#94a3b8;margin-top:5px;'>Detected: {str(anom["detected_at"])[:19]}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
        else:
            st.success("🟢 No active operational anomalies detected.")

        if zones:
            st.markdown("#### 🗺️ Zone Performance Breakdown")
            st.dataframe(pd.DataFrame(zones), use_container_width=True, hide_index=True)


# ------------------------------------------------------------------------------
# PAGE 4: CUSTOMER TRACKING
# ------------------------------------------------------------------------------
def render_customer_tracking_page():
    st.markdown("### 👥 Real-Time Customer & Staff Tracking Sessions")
    sess_resp = fetch_store_data("sessions", params={"limit": 150})
    sessions = sess_resp.get("sessions", [])

    if not sessions:
        st.info("No tracking sessions recorded yet. Start the traffic simulator or process a CCTV video.")
        return

    df = pd.DataFrame(sessions)
    df["role"] = df["is_staff"].apply(lambda x: "Staff" if x else "Customer")
    df["zones_path"] = df["zones_visited"].apply(lambda z: " → ".join(z) if z else "Entry Only")
    df["dwell_min"] = (df["dwell_seconds"] / 60.0).round(2)

    f1, f2, f3 = st.columns(3)
    with f1:
        role_filter = st.selectbox("Filter Role", ["All", "Customers Only", "Staff Only"])
    with f2:
        status_filter = st.selectbox("Filter Status", ["All", "In Store", "Exited"])
    with f3:
        conv_filter = st.selectbox("Conversion", ["All", "Converted Only"])

    filtered = df.copy()
    if role_filter == "Customers Only":
        filtered = filtered[~filtered["is_staff"]]
    elif role_filter == "Staff Only":
        filtered = filtered[filtered["is_staff"]]
    if status_filter != "All":
        filtered = filtered[filtered["status"] == status_filter]
    if conv_filter == "Converted Only":
        filtered = filtered[filtered["is_converted"]]

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Shown Sessions", len(filtered))
    m2.metric("Active In-Store", int((filtered["status"] == "In Store").sum()))
    m3.metric("Excluded Staff", int(filtered["is_staff"].sum()))
    m4.metric("Converted Checkouts", int(filtered["is_converted"].sum()))

    display_cols = [
        "tracker_id",
        "role",
        "staff_id",
        "status",
        "dwell_min",
        "is_converted",
        "basket_value",
        "zones_path",
        "entry_time",
    ]
    st.dataframe(filtered[display_cols], use_container_width=True, hide_index=True)


# ------------------------------------------------------------------------------
# PAGE 5: TRANSACTIONS
# ------------------------------------------------------------------------------
def render_transactions_page():
    st.markdown("### 💳 POS Transactions Ledger")
    tx_resp = fetch_store_data("transactions")
    tx_list = tx_resp.get("transactions", [])

    c1, c2, c3 = st.columns(3)
    c1.metric("Total Revenue", format_inr(float(tx_resp.get("total_sales", 0.0)), 2))
    c2.metric("Total Transactions", int(tx_resp.get("transaction_count", 0)))
    c3.metric("Avg. Basket Size", format_inr(float(tx_resp.get("avg_basket_size", 0.0)), 2))

    if not tx_list:
        st.info("No POS transactions found. Upload a `pos_transactions.csv` file in the sidebar.")
        return

    df_tx = pd.DataFrame(tx_list)
    fig_tx = px.area(
        df_tx.sort_values("timestamp"),
        x="timestamp",
        y="basket_value",
        title="Transaction Basket Value Timeline (₹)",
        color_discrete_sequence=["#22d3ee"],
    )
    fig_tx.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font_color="#e2e8f0",
    )
    st.plotly_chart(fig_tx, use_container_width=True)
    st.dataframe(df_tx, use_container_width=True, hide_index=True)


# ------------------------------------------------------------------------------
# PAGE 6: REPORTS
# ------------------------------------------------------------------------------
def render_reports_page():
    st.markdown("### 📄 Exportable Store Intelligence Reports")
    metrics_resp = fetch_store_data("metrics", time_params)
    heatmap_resp = fetch_store_data("heatmap", time_params)
    sess_resp = fetch_store_data("sessions", params={"limit": 500})
    tx_resp = fetch_store_data("transactions")

    report_bundle = {
        "generated_at": datetime.now(timezone.utc).replace(tzinfo=None).isoformat(),
        "store_id": STORE_ID,
        "timeframe": date_preset,
        "metrics": metrics_resp.get("metrics", {}),
        "heatmap": heatmap_resp.get("heatmap", []),
        "transactions_summary": {
            "total_sales": tx_resp.get("total_sales", 0.0),
            "transaction_count": tx_resp.get("transaction_count", 0),
            "avg_basket_size": tx_resp.get("avg_basket_size", 0.0),
        },
    }

    d1, d2, d3 = st.columns(3)
    with d1:
        st.download_button(
            "⬇️ Download Executive JSON Report",
            data=json.dumps(report_bundle, indent=2),
            file_name="store_intelligence_report.json",
            mime="application/json",
            use_container_width=True,
        )
    with d2:
        sessions = sess_resp.get("sessions", [])
        csv_sess = pd.DataFrame(sessions).to_csv(index=False) if sessions else "id,tracker_id\n"
        st.download_button(
            "⬇️ Download Visitor Sessions CSV",
            data=csv_sess,
            file_name="visitor_sessions.csv",
            mime="text/csv",
            use_container_width=True,
        )
    with d3:
        txs = tx_resp.get("transactions", [])
        csv_tx = pd.DataFrame(txs).to_csv(index=False) if txs else "transaction_id,basket_value\n"
        st.download_button(
            "⬇️ Download POS Transactions CSV",
            data=csv_tx,
            file_name="pos_transactions_export.csv",
            mime="text/csv",
            use_container_width=True,
        )

    st.json(report_bundle)


# ------------------------------------------------------------------------------
# PAGE 7: SETTINGS
# ------------------------------------------------------------------------------
def render_settings_page():
    st.markdown("### ⚙️ System & Spatial Layout Settings")
    layout_data = fetch_store_data("layout")

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("#### 🔗 Backend & CV Configuration")
        st.json(
            {
                "api_base_url": API_BASE_URL,
                "store_id": STORE_ID,
                "video_directory": VIDEO_DIR,
                "staff_dwell_limit_seconds": settings.STAFF_DWELL_LIMIT_SECONDS,
                "abandonment_dwell_limit_seconds": settings.ABANDONMENT_DWELL_LIMIT_SECONDS,
                "database_connected": db_ok,
            }
        )
    with col2:
        st.markdown("#### 🗺️ Active Spatial Layout (`store_layout.json`)")
        if layout_data:
            st.json(layout_data)
        else:
            st.warning("Could not load layout configuration from backend.")


# ------------------------------------------------------------------------------
# Main Page Router
# ------------------------------------------------------------------------------
active_page = st.session_state["active_page"]
if active_page == "Overview":
    render_overview_page()
elif active_page == "Live CCTV":
    render_live_cctv_page()
elif active_page == "Store Analytics":
    render_store_analytics_page()
elif active_page == "Customer Tracking":
    render_customer_tracking_page()
elif active_page == "Transactions":
    render_transactions_page()
elif active_page == "Reports":
    render_reports_page()
elif active_page == "Settings":
    render_settings_page()
