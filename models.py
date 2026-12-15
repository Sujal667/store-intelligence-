import uuid
import datetime
from sqlalchemy import Column, String, DateTime, Boolean, ForeignKey, Integer, Float, Numeric, JSON, Index
from sqlalchemy.orm import relationship
from app.database import Base

def generate_uuid():
    return str(uuid.uuid4())

class Store(Base):
    __tablename__ = "stores"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    name = Column(String(255), nullable=False)
    location = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    # Relationships
    cameras = relationship("Camera", back_populates="store", cascade="all, delete-orphan")
    zones = relationship("Zone", back_populates="store", cascade="all, delete-orphan")
    sessions = relationship("VisitorSession", back_populates="store", cascade="all, delete-orphan")


class Camera(Base):
    __tablename__ = "cameras"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    store_id = Column(String(36), ForeignKey("stores.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(100), nullable=False)  # 'Entry Camera', etc.
    rtsp_url = Column(String(255), nullable=True)
    camera_type = Column(String(50), nullable=False)  # 'entry', 'floor', 'billing'
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    # Relationships
    store = relationship("Store", back_populates="cameras")
    events = relationship("VisitorEvent", back_populates="camera")


class Zone(Base):
    __tablename__ = "zones"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    store_id = Column(String(36), ForeignKey("stores.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(100), nullable=False)  # 'Entry Zone', 'Apparel Zone A', etc.
    polygon_coordinates = Column(JSON, nullable=False)  # list of [x, y] coordinates
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    # Relationships
    store = relationship("Store", back_populates="zones")


class VisitorSession(Base):
    __tablename__ = "visitor_sessions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    store_id = Column(String(36), ForeignKey("stores.id", ondelete="CASCADE"), nullable=False)
    tracker_id = Column(Integer, nullable=False)  # Tracker ID from CV
    entry_time = Column(DateTime, nullable=False, default=datetime.datetime.utcnow)
    exit_time = Column(DateTime, nullable=True)
    is_staff = Column(Boolean, default=False)
    staff_exclusion_reason = Column(String(100), nullable=True)  # 'uniform_color', 'duration', etc.
    staff_id = Column(String(50), nullable=True)  # Unique staff ID e.g., 'STAFF-01'
    is_converted = Column(Boolean, default=False)
    basket_value = Column(Numeric(10, 2), default=0.00)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    # Relationships
    store = relationship("Store", back_populates="sessions")
    events = relationship("VisitorEvent", back_populates="session", cascade="all, delete-orphan")


class VisitorEvent(Base):
    __tablename__ = "visitor_events"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    session_id = Column(String(36), ForeignKey("visitor_sessions.id", ondelete="CASCADE"), nullable=False)
    camera_id = Column(String(36), ForeignKey("cameras.id", ondelete="SET NULL"), nullable=True)
    event_type = Column(String(50), nullable=False)  # 'ENTRY', 'EXIT', 'ZONE_ENTER', 'ZONE_EXIT', etc.
    zone_name = Column(String(100), nullable=True)
    dwell_duration = Column(Float, nullable=True)  # Dwell time in seconds
    timestamp = Column(DateTime, nullable=False, default=datetime.datetime.utcnow)
    metadata_json = Column(JSON, nullable=True)  # custom metadata e.g. bounding box

    # Relationships
    session = relationship("VisitorSession", back_populates="events")
    camera = relationship("Camera", back_populates="events")

# Database Indexes for rapid lookup performance
Index("idx_events_timestamp", VisitorEvent.timestamp.desc())
Index("idx_events_session_id", VisitorEvent.session_id)
Index("idx_sessions_store_id", VisitorSession.store_id)
Index("idx_sessions_entry_time", VisitorSession.entry_time.desc())
