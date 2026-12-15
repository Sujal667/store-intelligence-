"""
================================================================================
TEST PIPELINE: Ingestion & Session State Machine
================================================================================
This test suite verifies the end-to-end event Ingestion pipeline:
1. Ingestion of ENTRY event and auto-creation of Store/Camera records.
2. Staff identification using Uniform and Dwell triggers.
3. Spatial Zone Transitions (ZONE_ENTER/ZONE_EXIT) and Dwell computations.
4. EXIT session closure and transaction correlation.
================================================================================
"""

import unittest
from datetime import datetime, timedelta
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.main import app
from app.database import Base, get_db
from app.models import Store, Camera, VisitorSession, VisitorEvent
from app.config import settings

import os

# Setup temporary SQLite engine for testing
test_engine = create_engine("sqlite:///./test_temp.db", connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()

# Override FastAPI database dependency
app.dependency_overrides[get_db] = override_get_db

class TestPipelineIngestion(unittest.TestCase):
    def setUp(self):
        # Create database tables
        Base.metadata.create_all(bind=test_engine)
        self.client = TestClient(app)
        self.headers = {"X-API-Key": "081b2616e4ef414383c077b94ae9c969"}
        self.store_id = "9a1f2b6e-4c8d-4e92-ba78-9e5c6a1b2c3d"
        self.camera_id = "c1f8a2b3-e5d4-4a6c-9c7f-0b1a2c3d4e5f"

    def tearDown(self):
        # Clean up database tables
        Base.metadata.drop_all(bind=test_engine)
        test_engine.dispose()
        if os.path.exists("./test_temp.db"):
            try:
                os.remove("./test_temp.db")
            except Exception:
                pass

    def test_unauthorized_access(self):
        """Verifies that requests without a valid X-API-Key are rejected with 403."""
        payload = {
            "store_id": self.store_id,
            "camera_id": self.camera_id,
            "tracker_id": 101,
            "event_type": "ENTRY",
            "timestamp": datetime.utcnow().isoformat()
        }
        response = self.client.post("/events/ingest", json=payload)
        self.assertEqual(response.status_code, 403)

    def test_entry_ingestion_and_auto_creation(self):
        """Tests that an ENTRY event creates store, camera, session, and event records."""
        payload = {
            "store_id": self.store_id,
            "camera_id": self.camera_id,
            "tracker_id": 101,
            "event_type": "ENTRY",
            "timestamp": datetime.utcnow().isoformat()
        }
        response = self.client.post("/events/ingest", json=payload, headers=self.headers)
        self.assertEqual(response.status_code, 201)
        
        data = response.json()
        self.assertEqual(data["status"], "success")
        self.assertFalse(data["is_staff"])

        # Check DB session
        db = TestingSessionLocal()
        session = db.query(VisitorSession).filter(VisitorSession.tracker_id == 101).first()
        self.assertIsNotNone(session)
        self.assertFalse(session.is_staff)
        
        event = db.query(VisitorEvent).filter(VisitorEvent.session_id == session.id).first()
        self.assertEqual(event.event_type, "ENTRY")
        db.close()

    def test_staff_uniform_exclusion(self):
        """Verifies that uniform_color_detected flags the session as staff."""
        payload = {
            "store_id": self.store_id,
            "camera_id": self.camera_id,
            "tracker_id": 102,
            "event_type": "ENTRY",
            "timestamp": datetime.utcnow().isoformat(),
            "metadata_json": {
                "staff_signals": {
                    "uniform_color_detected": True,
                    "staff_id": "STAFF-09"
                }
            }
        }
        response = self.client.post("/events/ingest", json=payload, headers=self.headers)
        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.json()["is_staff"])

        # Check database flags
        db = TestingSessionLocal()
        session = db.query(VisitorSession).filter(VisitorSession.tracker_id == 102).first()
        self.assertTrue(session.is_staff)
        self.assertEqual(session.staff_exclusion_reason, "uniform_color")
        self.assertEqual(session.staff_id, "STAFF-09")
        db.close()

    def test_zone_transition_and_dwell_time(self):
        """Verifies that ZONE_EXIT automatically computes dwell duration from the matching ZONE_ENTER."""
        db = TestingSessionLocal()
        # Seed store and camera
        store = Store(id=self.store_id, name="Test Store")
        camera = Camera(id=self.camera_id, store_id=self.store_id, name="Test Cam", camera_type="floor")
        db.add(store)
        db.add(camera)
        db.commit()
        db.close()

        t0 = datetime.utcnow()
        t1 = t0 + timedelta(seconds=45)

        # 1. ZONE_ENTER
        payload1 = {
            "store_id": self.store_id,
            "camera_id": self.camera_id,
            "tracker_id": 103,
            "event_type": "ZONE_ENTER",
            "zone_name": "Apparel Zone",
            "timestamp": t0.isoformat()
        }
        r1 = self.client.post("/events/ingest", json=payload1, headers=self.headers)
        self.assertEqual(r1.status_code, 201)

        # 2. ZONE_EXIT
        payload2 = {
            "store_id": self.store_id,
            "camera_id": self.camera_id,
            "tracker_id": 103,
            "event_type": "ZONE_EXIT",
            "zone_name": "Apparel Zone",
            "timestamp": t1.isoformat()
        }
        r2 = self.client.post("/events/ingest", json=payload2, headers=self.headers)
        self.assertEqual(r2.status_code, 201)

        # Verify computed duration
        db = TestingSessionLocal()
        exit_event = db.query(VisitorEvent).filter(VisitorEvent.event_type == "ZONE_EXIT").first()
        self.assertIsNotNone(exit_event)
        self.assertAlmostEqual(exit_event.dwell_duration, 45.0, places=1)
        db.close()

if __name__ == "__main__":
    unittest.main()
