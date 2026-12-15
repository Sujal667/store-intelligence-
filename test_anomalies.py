import unittest
from datetime import datetime, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import Store, Camera, VisitorSession, VisitorEvent
from app.analytics.anomalies import scan_store_anomalies

# Setup test in-memory SQLite engine
test_engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

class TestOperationalAnomalies(unittest.TestCase):
    def setUp(self):
        Base.metadata.create_all(bind=test_engine)
        self.db = TestingSessionLocal()
        self.store_id = "9a1f2b6e-4c8d-4e92-ba78-9e5c6a1b2c3d"
        self.camera_id = "c1f8a2b3-e5d4-4a6c-9c7f-0b1a2c3d4e5f"

        # Create store config
        store = Store(id=self.store_id, name="Test Store")
        camera = Camera(id=self.camera_id, store_id=self.store_id, name="Test Cam", camera_type="billing")
        self.db.add(store)
        self.db.add(camera)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(bind=test_engine)

    def test_no_anomalies_fallback(self):
        """Verifies that the anomaly engine defaults to a safe warning fallback when database has no events."""
        anomalies = scan_store_anomalies(self.store_id, self.db)
        # Should return a default warning fallback
        self.assertEqual(len(anomalies), 1)
        self.assertEqual(anomalies[0]["anomaly_type"], "QUEUE_OVERFLOW")
        self.assertEqual(anomalies[0]["severity"], "warning")

    def test_entry_spike_anomaly(self):
        """Tests that creating 15 entries in the last 10 minutes triggers an ENTRY_SPIKE warning."""
        now = datetime.utcnow()
        for i in range(15):
            session = VisitorSession(
                store_id=self.store_id,
                tracker_id=300 + i,
                entry_time=now - timedelta(minutes=2),
                is_staff=False
            )
            self.db.add(session)
        self.db.commit()

        anomalies = scan_store_anomalies(self.store_id, self.db)
        
        # Verify ENTRY_SPIKE is present in alerts
        spike_alert = next((a for a in anomalies if a["anomaly_type"] == "ENTRY_SPIKE"), None)
        self.assertIsNotNone(spike_alert)
        self.assertEqual(spike_alert["severity"], "warning")
        self.assertIn("Sudden crowd influx", spike_alert["message"])

    def test_long_queue_wait_anomaly(self):
        """Tests that average queue dwell times > 240 seconds triggers a LONG_QUEUE_WAIT alert."""
        now = datetime.utcnow()
        # Seed 3 sessions with high wait times in the queue
        for i in range(3):
            session = VisitorSession(
                store_id=self.store_id,
                tracker_id=400 + i,
                entry_time=now - timedelta(minutes=20),
                is_staff=False
            )
            self.db.add(session)
            self.db.commit()

            # Entering queue
            e_enter = VisitorEvent(session_id=session.id, camera_id=self.camera_id, event_type="ZONE_ENTER", zone_name="Billing Queue Zone", timestamp=now - timedelta(minutes=15))
            # Exiting queue with 300s (5m) wait
            e_exit = VisitorEvent(session_id=session.id, camera_id=self.camera_id, event_type="ZONE_EXIT", zone_name="Billing Queue Zone", dwell_duration=300.0, timestamp=now - timedelta(minutes=10))
            self.db.add_all([e_enter, e_exit])
            self.db.commit()

        anomalies = scan_store_anomalies(self.store_id, self.db)
        
        # Verify LONG_QUEUE_WAIT alert is triggered
        wait_alert = next((a for a in anomalies if a["anomaly_type"] == "LONG_QUEUE_WAIT"), None)
        self.assertIsNotNone(wait_alert)
        self.assertEqual(wait_alert["severity"], "warning")
        self.assertIn("wait: 5.0 minutes", wait_alert["message"])

if __name__ == "__main__":
    unittest.main()
