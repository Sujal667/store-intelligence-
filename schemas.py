from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, List
from datetime import datetime

class EventIngest(BaseModel):
    store_id: str = Field(..., description="Unique Store Identifier")
    camera_id: str = Field(..., description="Unique Camera Identifier")
    tracker_id: int = Field(..., description="Entity Tracking ID from ByteTrack/DeepSORT")
    event_type: str = Field(..., description="Type of event: ENTRY, EXIT, ZONE_ENTER, ZONE_EXIT, etc.")
    zone_name: Optional[str] = Field(None, description="Active store zone boundary name")
    dwell_duration: Optional[float] = Field(None, description="Time spent in the zone in seconds")
    timestamp: datetime = Field(default_factory=datetime.utcnow, description="Timestamp of event occurrence")
    metadata_json: Optional[Dict[str, Any]] = Field(None, description="Additional custom metadata from detector")

    class Config:
        json_schema_extra = {
            "example": {
                "store_id": "9a1f2b6e-4c8d-4e92-ba78-9e5c6a1b2c3d",
                "camera_id": "c2f8a2b3-e5d4-4a6c-9c7f-0b1a2c3d4e6f",
                "tracker_id": 104,
                "event_type": "ZONE_ENTER",
                "zone_name": "Apparel Zone",
                "timestamp": "2026-05-31T09:30:00Z",
                "dwell_duration": 45.2,
                "metadata_json": {
                    "confidence": 0.91,
                    "bbox": [120, 200, 250, 450],
                    "staff_signals": {"uniform_color_detected": False}
                }
            }
        }

class EventResponse(BaseModel):
    status: str
    event_id: str
    session_id: str
    is_staff: bool

class StoreMetrics(BaseModel):
    store_id: str
    unique_visitors: int
    conversion_rate: float
    average_dwell_time_seconds: float
    average_queue_dwell_seconds: float
    abandonment_rate: float
    live_visitor_count: int

class MetricResponse(BaseModel):
    store_id: str
    metrics: StoreMetrics

class FunnelStage(BaseModel):
    stage: str
    count: int
    percentage: float

class FunnelResponse(BaseModel):
    store_id: str
    funnel: List[FunnelStage]

class HeatmapItem(BaseModel):
    zone: str
    visit_count: int
    avg_dwell_seconds: float
    popularity_score: float

class HeatmapResponse(BaseModel):
    store_id: str
    heatmap: List[HeatmapItem]

class AnomalyItem(BaseModel):
    id: str
    anomaly_type: str
    severity: str
    message: str
    detected_at: datetime

class AnomalyResponse(BaseModel):
    store_id: str
    anomalies: List[AnomalyItem]
