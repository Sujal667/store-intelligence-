import json
import os
from fastapi import APIRouter, Depends, HTTPException, status, Security # type: ignore
from fastapi.security.api_key import APIKeyHeader # type: ignore
from sqlalchemy.orm import Session # type: ignore
from datetime import datetime, timedelta
from typing import List
import pandas as pd # type: ignore

from app.database import get_db
from app.models import VisitorSession, VisitorEvent, Store, Camera, Zone
from app.api.schemas import (
    EventIngest, EventResponse, MetricResponse, StoreMetrics,
    FunnelResponse, FunnelStage, HeatmapResponse, HeatmapItem,
    AnomalyResponse, AnomalyItem
)
from app.analytics.metric_service import calculate_metrics, load_pos_transactions
from app.analytics.funnel import calculate_conversion_funnel
from app.analytics.heatmap import calculate_zone_heatmap
from app.analytics.anomalies import scan_store_anomalies
from app.config import settings

API_KEY = settings.API_KEY
API_KEY_NAME = "X-API-Key"
api_key_header = APIKeyHeader(name=API_KEY_NAME, auto_error=False)

def get_api_key(header_key: str = Security(api_key_header)):
    if header_key == API_KEY:
        return header_key
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Could not validate credentials"
    )

router = APIRouter(dependencies=[Depends(get_api_key)])

@router.post("/events/ingest", response_model=EventResponse, status_code=status.HTTP_201_CREATED)
def ingest_event(payload: EventIngest, db: Session = Depends(get_db)):
    """
    Ingests real-time CV tracking events.
    - Manages VisitorSession lifecycle (ENTRY, EXIT)
    - Links spatial zone transitions (ZONE_ENTER, ZONE_EXIT) and calculates dwell durations
    - Automatically filters staff members
    - Correlates checkout exit events with POS transaction data to mark conversions
    """
    store = db.query(Store).filter(Store.id == payload.store_id).first()
    if not store:
        # Auto-create store if it doesn't exist to make deployment seamless
        store = Store(id=payload.store_id, name="Auto Created Store")
        db.add(store)
        db.commit()
        db.refresh(store)

    camera = db.query(Camera).filter(Camera.id == payload.camera_id).first()
    if not camera:
        # Auto-create camera if not exists
        camera = Camera(
            id=payload.camera_id, 
            store_id=payload.store_id, 
            name=f"Auto Camera {payload.camera_id[:8]}", 
            camera_type="floor"
        )
        db.add(camera)
        db.commit()
        db.refresh(camera)

    # 1. Fetch or create Visitor Session
    # Match an active session for the same tracker_id that hasn't exited yet
    session = db.query(VisitorSession).filter(
        VisitorSession.store_id == payload.store_id,
        VisitorSession.tracker_id == payload.tracker_id,
        VisitorSession.exit_time == None
    ).order_by(VisitorSession.entry_time.desc()).first()

    is_new = False
    if not session:
        # If no active session, create a new visitor session
        session = VisitorSession(
            store_id=payload.store_id,
            tracker_id=payload.tracker_id,
            entry_time=payload.timestamp,
            is_staff=False
        )
        db.add(session)
        db.commit()
        db.refresh(session)
        is_new = True

    # 2. Apply Staff Exclusion Logic
    # Check A: Metadata color uniforms
    if payload.metadata_json and payload.metadata_json.get("staff_signals", {}).get("uniform_color_detected"):
        session.is_staff = True
        session.staff_exclusion_reason = "uniform_color"
        
        # Save unique staff ID from metadata if present
        meta_staff_id = payload.metadata_json.get("staff_signals", {}).get("staff_id")
        if meta_staff_id:
            session.staff_id = meta_staff_id
    
    # Check B: Excessive dwell time limit
    if not session.is_staff:
        dwell_duration = (payload.timestamp - session.entry_time).total_seconds()
        if dwell_duration > settings.STAFF_DWELL_LIMIT_SECONDS:
            session.is_staff = True
            session.staff_exclusion_reason = "dwell_duration_exceeded"

    db.commit()

    # 3. Create and store the event
    new_event = VisitorEvent(
        session_id=session.id,
        camera_id=payload.camera_id,
        event_type=payload.event_type,
        zone_name=payload.zone_name,
        dwell_duration=payload.dwell_duration,
        timestamp=payload.timestamp,
        metadata_json=payload.metadata_json
    )
    db.add(new_event)
    db.commit()

    # 4. Handle Dwell calculations on ZONE_EXIT
    if payload.event_type == "ZONE_EXIT" and payload.zone_name:
        # Find matching ZONE_ENTER to calculate exact duration if not supplied
        enter_event = db.query(VisitorEvent).filter(
            VisitorEvent.session_id == session.id,
            VisitorEvent.event_type == "ZONE_ENTER",
            VisitorEvent.zone_name == payload.zone_name,
            VisitorEvent.timestamp < payload.timestamp
        ).order_by(VisitorEvent.timestamp.desc()).first()

        if enter_event and not payload.dwell_duration:
            duration = (payload.timestamp - enter_event.timestamp).total_seconds()
            new_event.dwell_duration = duration
            db.commit()

    # 5. Handle SESSION EXIT and Transaction Matching
    if payload.event_type == "EXIT":
        session.exit_time = payload.timestamp
        db.commit()

        # Correlate exit sessions with POS transactions to verify conversion
        try:
            pos_df = pd.read_csv(settings.POS_TRANSACTIONS_PATH)
            # Strip whitespace from column headers to handle layout variations
            pos_df.columns = pos_df.columns.str.strip()
            
            # Support both standard basket_value and basket_value_inr schemas
            if "basket_value_inr" in pos_df.columns and "basket_value" not in pos_df.columns:
                pos_df["basket_value"] = pos_df["basket_value_inr"]
                
            # Clean up timezone info (convert to timezone-naive UTC) to prevent timezone-mismatch errors
            pos_df['timestamp'] = pd.to_datetime(pos_df['timestamp']).dt.tz_localize(None)
            
            # Look for transactions around session exit window (exit_time +/- 5 minutes)
            session_exit_dt = pd.to_datetime(payload.timestamp).tz_localize(None)
            time_window_start = session_exit_dt - timedelta(minutes=5)
            time_window_end = session_exit_dt + timedelta(minutes=5)

            matched_tx = pos_df[
                (pos_df['store_id'] == payload.store_id) & 
                (pos_df['timestamp'] >= time_window_start) & 
                (pos_df['timestamp'] <= time_window_end)
            ]

            if not matched_tx.empty:
                # Get the first transaction that hasn't been claimed or simply match the closest one
                tx_record = matched_tx.iloc[0]
                session.is_converted = True
                session.basket_value = float(tx_record['basket_value'])
                db.commit()
        except Exception as e:
            # Silent catch if file read fails during high-throughput
            print(f"POS correlation bypassed: {e}")

    return {
        "status": "success",
        "event_id": new_event.id,
        "session_id": session.id,
        "is_staff": session.is_staff
    }

@router.get("/stores/{id}/metrics", response_model=MetricResponse)
def get_metrics(id: str, start_time: str = None, end_time: str = None, db: Session = Depends(get_db)):
    """Fetches key analytical metrics for the store dashboard."""
    start_dt = datetime.fromisoformat(start_time) if start_time else None
    end_dt = datetime.fromisoformat(end_time) if end_time else None
    
    try:
        metrics_dict = calculate_metrics(id, db, start_dt, end_dt)
        return {"store_id": id, "metrics": metrics_dict}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/stores/{id}/funnel", response_model=FunnelResponse)
def get_funnel(id: str, start_time: str = None, end_time: str = None, db: Session = Depends(get_db)):
    """Computes store progression funnel percentages."""
    start_dt = datetime.fromisoformat(start_time) if start_time else None
    end_dt = datetime.fromisoformat(end_time) if end_time else None
    
    try:
        funnel_data = calculate_conversion_funnel(id, db, start_dt, end_dt)
        return {"store_id": id, "funnel": funnel_data}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/stores/{id}/heatmap", response_model=HeatmapResponse)
def get_heatmap(id: str, start_time: str = None, end_time: str = None, db: Session = Depends(get_db)):
    """Aggregates zone tracking frequencies and dwell statistics."""
    start_dt = datetime.fromisoformat(start_time) if start_time else None
    end_dt = datetime.fromisoformat(end_time) if end_time else None
    
    try:
        heatmap_data = calculate_zone_heatmap(id, db, start_dt, end_dt)
        return {"store_id": id, "heatmap": heatmap_data}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/stores/{id}/anomalies", response_model=AnomalyResponse)
def get_anomalies(id: str, db: Session = Depends(get_db)):
    """Performs operational checks and raises active warning exceptions."""
    try:
        anomalies_data = scan_store_anomalies(id, db)
        return {"store_id": id, "anomalies": anomalies_data}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/stores/{id}/sessions")
def get_store_sessions(id: str, limit: int = 100, db: Session = Depends(get_db)):
    """Returns recent visitor and staff tracking sessions with zone journeys."""
    try:
        sessions = (
            db.query(VisitorSession)
            .filter(VisitorSession.store_id == id)
            .order_by(VisitorSession.entry_time.desc())
            .limit(limit)
            .all()
        )
        session_ids = [s.id for s in sessions]
        zones_by_session: dict[str, list[str]] = {}
        if session_ids:
            events = (
                db.query(VisitorEvent.session_id, VisitorEvent.zone_name)
                .filter(
                    VisitorEvent.session_id.in_(session_ids),
                    VisitorEvent.zone_name != None,
                )
                .order_by(VisitorEvent.timestamp.asc())
                .all()
            )
            for sid, zname in events:
                lst = zones_by_session.setdefault(sid, [])
                if zname and (not lst or lst[-1] != zname):
                    lst.append(zname)

        now = datetime.utcnow()
        results = []
        for s in sessions:
            end_ref = s.exit_time or now
            dwell_sec = max(0.0, (end_ref - s.entry_time).total_seconds())
            results.append({
                "id": s.id,
                "tracker_id": s.tracker_id,
                "is_staff": bool(s.is_staff),
                "staff_id": s.staff_id,
                "staff_exclusion_reason": s.staff_exclusion_reason,
                "entry_time": s.entry_time.isoformat() if s.entry_time else None,
                "exit_time": s.exit_time.isoformat() if s.exit_time else None,
                "status": "In Store" if s.exit_time is None else "Exited",
                "dwell_seconds": round(dwell_sec, 1),
                "is_converted": bool(s.is_converted),
                "basket_value": float(s.basket_value or 0.0),
                "zones_visited": zones_by_session.get(s.id, []),
            })
        return {"store_id": id, "sessions": results}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/stores/{id}/transactions")
def get_store_transactions(id: str, start_time: str = None, end_time: str = None):
    """Returns POS transactions and revenue summary for the store."""
    try:
        df = load_pos_transactions()
        if not df.empty and "store_id" in df.columns:
            df = df[df["store_id"] == id]
        if not df.empty and start_time:
            df = df[df["timestamp"] >= datetime.fromisoformat(start_time)]
        if not df.empty and end_time:
            df = df[df["timestamp"] <= datetime.fromisoformat(end_time)]

        if df.empty:
            return {
                "store_id": id,
                "total_sales": 0.0,
                "transaction_count": 0,
                "avg_basket_size": 0.0,
                "transactions": [],
            }

        df = df.sort_values("timestamp", ascending=False)
        total_sales = float(df["basket_value"].sum())
        tx_count = int(len(df))
        avg_basket = total_sales / tx_count if tx_count > 0 else 0.0
        records = [
            {
                "transaction_id": str(row.get("transaction_id", "")),
                "store_id": str(row.get("store_id", id)),
                "timestamp": row["timestamp"].isoformat() if pd.notna(row["timestamp"]) else "",
                "basket_value": round(float(row.get("basket_value", 0.0)), 2),
            }
            for _, row in df.iterrows()
        ]
        return {
            "store_id": id,
            "total_sales": round(total_sales, 2),
            "transaction_count": tx_count,
            "avg_basket_size": round(avg_basket, 2),
            "transactions": records,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/stores/{id}/traffic-sales")
def get_traffic_sales(id: str, start_time: str = None, end_time: str = None, db: Session = Depends(get_db)):
    """Aggregates hourly visitor traffic and POS sales for the Store Traffic & Sales chart."""
    try:
        start_dt = datetime.fromisoformat(start_time) if start_time else (datetime.utcnow() - timedelta(days=30))
        end_dt = datetime.fromisoformat(end_time) if end_time else (datetime.utcnow() + timedelta(days=1))

        sessions = (
            db.query(VisitorSession)
            .filter(
                VisitorSession.store_id == id,
                VisitorSession.is_staff == False,
                VisitorSession.entry_time.between(start_dt, end_dt),
            )
            .all()
        )
        hourly_visitors = {h: 0 for h in range(8, 22)}
        for s in sessions:
            if s.entry_time:
                hr = s.entry_time.hour
                if hr in hourly_visitors:
                    hourly_visitors[hr] += 1

        pos_df = load_pos_transactions()
        if not pos_df.empty and "store_id" in pos_df.columns:
            pos_df = pos_df[pos_df["store_id"] == id]

        hourly_sales = {h: 0.0 for h in range(8, 22)}
        if not pos_df.empty:
            for _, row in pos_df.iterrows():
                ts = row.get("timestamp")
                if pd.notna(ts):
                    hr = int(ts.hour)
                    if hr in hourly_sales:
                        hourly_sales[hr] += float(row.get("basket_value", 0.0))

        total_sales = float(pos_df["basket_value"].sum()) if not pos_df.empty else 0.0
        tx_count = int(len(pos_df)) if not pos_df.empty else 0
        avg_basket = total_sales / tx_count if tx_count > 0 else 0.0

        series = []
        for h in range(8, 21):
            label = f"{h} AM" if h < 12 else ("12 PM" if h == 12 else f"{h - 12} PM")
            series.append({
                "hour": h,
                "label": label,
                "visitors": hourly_visitors.get(h, 0),
                "sales": round(hourly_sales.get(h, 0.0), 2),
            })

        return {
            "store_id": id,
            "total_sales": round(total_sales, 2),
            "transaction_count": tx_count,
            "avg_basket_size": round(avg_basket, 2),
            "series": series,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/stores/{id}/layout")
def get_store_layout(id: str):
    """Returns the active spatial layout JSON configuration."""
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    uploaded_layout = os.path.join(base_dir, "store_layout_uploaded.json")
    layout_path = uploaded_layout if os.path.exists(uploaded_layout) else settings.LAYOUT_FILE_PATH
    try:
        with open(layout_path, "r") as f:
            return json.load(f)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to load layout: {e}")
