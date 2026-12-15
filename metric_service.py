import pandas as pd # type: ignore
from datetime import datetime, timedelta
from sqlalchemy.orm import Session # type: ignore
from sqlalchemy import func # type: ignore
from app.models import VisitorSession, VisitorEvent, Camera
from app.config import settings


def load_pos_transactions() -> pd.DataFrame:
    """Loads POS transactions from pos_transactions.csv as a pandas DataFrame."""
    try:
        df = pd.read_csv(settings.POS_TRANSACTIONS_PATH)
        # Strip whitespace from column headers to handle layout variations
        df.columns = df.columns.str.strip()
        
        # Support both standard basket_value and basket_value_inr schemas
        if "basket_value_inr" in df.columns and "basket_value" not in df.columns:
            df["basket_value"] = df["basket_value_inr"]
            
        df['timestamp'] = pd.to_datetime(df['timestamp']).dt.tz_localize(None)
        return df
    except Exception as e:
        print(f"Error loading POS transactions: {e}")
        return pd.DataFrame(columns=["transaction_id", "store_id", "timestamp", "basket_value"])

def calculate_metrics(store_id: str, db: Session, start_time: datetime = None, end_time: datetime = None) -> dict:
    """
    Computes key retail metrics:
    - Unique Visitors (excluding staff)
    - Conversion Rate (matching checkouts to POS transactions)
    - Average Dwell Time
    - Average Queue Dwell Time
    - Queue Abandonment Rate
    - Live Visitor Count (inside store)
    """
    if not start_time:
        start_time = datetime.utcnow() - timedelta(days=1)
    if not end_time:
        end_time = datetime.utcnow()

    # 1. Unique Customer Visitors (is_staff = False)
    visitors_query = db.query(VisitorSession).filter(
        VisitorSession.store_id == store_id,
        VisitorSession.is_staff == False,
        VisitorSession.entry_time.between(start_time, end_time)
    )
    visitor_sessions = visitors_query.all()
    unique_visitors = len(visitor_sessions)

    # 2. Average Dwell Time (excluding staff)
    completed_sessions = [s for s in visitor_sessions if s.exit_time is not None]
    if completed_sessions:
        total_dwell = sum((s.exit_time - s.entry_time).total_seconds() for s in completed_sessions)
        avg_dwell = total_dwell / len(completed_sessions)
    else:
        avg_dwell = 0.0

    # 3. Live Visitors (Inside the store now)
    live_visitor_count = db.query(VisitorSession).filter(
        VisitorSession.store_id == store_id,
        VisitorSession.is_staff == False,
        VisitorSession.exit_time == None
    ).count()

    # 4. Queue Dwell Times
    queue_exit_events = db.query(VisitorEvent).join(VisitorSession).filter(
        VisitorSession.store_id == store_id,
        VisitorSession.is_staff == False,
        VisitorEvent.event_type == "ZONE_EXIT",
        VisitorEvent.zone_name == "Billing Queue Zone",
        VisitorEvent.timestamp.between(start_time, end_time)
    ).all()
    
    avg_queue_dwell = 0.0
    if queue_exit_events:
        valid_dwells = [e.dwell_duration for e in queue_exit_events if e.dwell_duration is not None]
        if valid_dwells:
            avg_queue_dwell = sum(valid_dwells) / len(valid_dwells)

    # 5. Queue Abandonment Rate
    queue_joins = db.query(VisitorEvent).join(VisitorSession).filter(
        VisitorSession.store_id == store_id,
        VisitorSession.is_staff == False,
        VisitorEvent.event_type == "BILLING_QUEUE_JOIN",
        VisitorEvent.timestamp.between(start_time, end_time)
    ).count()

    queue_abandons = db.query(VisitorEvent).join(VisitorSession).filter(
        VisitorSession.store_id == store_id,
        VisitorSession.is_staff == False,
        VisitorEvent.event_type == "BILLING_QUEUE_ABANDON",
        VisitorEvent.timestamp.between(start_time, end_time)
    ).count()

    abandonment_rate = 0.0
    if queue_joins > 0:
        abandonment_rate = queue_abandons / queue_joins

    # 6. Conversion Rate (matched transaction count / total completed visitor sessions)
    # Map POS transactions inside the active time window
    pos_df = load_pos_transactions()
    pos_filtered = pos_df[
        (pos_df['store_id'] == store_id) & 
        (pos_df['timestamp'] >= start_time) & 
        (pos_df['timestamp'] <= end_time)
    ]
    transaction_count = len(pos_filtered)

    # If sessions have is_converted flag set from our checkout event matching, use that, else calculate
    converted_sessions_count = db.query(VisitorSession).filter(
        VisitorSession.store_id == store_id,
        VisitorSession.is_staff == False,
        VisitorSession.is_converted == True,
        VisitorSession.entry_time.between(start_time, end_time)
    ).count()

    conversion_rate = 0.0
    if unique_visitors > 0:
        # Fallback to pos transaction count matching if DB matching is not fully populated yet
        matched_conversions = max(converted_sessions_count, transaction_count)
        conversion_rate = min(1.0, matched_conversions / unique_visitors)

    return {
        "store_id": store_id,
        "unique_visitors": unique_visitors,
        "conversion_rate": round(conversion_rate, 4),
        "average_dwell_time_seconds": round(avg_dwell, 1),
        "average_queue_dwell_seconds": round(avg_queue_dwell, 1),
        "abandonment_rate": round(abandonment_rate, 4),
        "live_visitor_count": live_visitor_count
    }
