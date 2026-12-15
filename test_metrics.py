import unittest
from datetime import datetime, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import Store, Camera, VisitorSession, VisitorEvent
from app.analytics.metric_service import calculate_metrics
from app.analytics.funnel import calculate_conversion_funnel
from app.analytics.heatmap import calculate_zone_heatmap

# Setup test in-memory SQLite engine
test_engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

class TestMetricsCalculations(unittest.TestCase):
    def setUp(self):
        Base.metadata.create_all(bind=test_engine)
        self.db = TestingSessionLocal()
        self.store_id = "9a1f2b6e-4c8d-4e92-ba78-9e5c6a1b2c3d"
        self.camera_id = "c1f8a2b3-e5d4-4a6c-9c7f-0b1a2c3d4e5f"

        # 1. Create store configuration
        store = Store(id=self.store_id, name="Test Store")
        camera = Camera(id=self.camera_id, store_id=self.store_id, name="Test Cam", camera_type="floor")
        self.db.add(store)
        self.db.add(camera)
        self.db.commit()

        # 2. Seed mock visitor sessions and events
        # Customer Session 1: Entered 30m ago, stayed 10m, browsed Apparel, converted
        s1_entry = datetime.utcnow() - timedelta(minutes=30)
        s1_exit = s1_entry + timedelta(minutes=10)
        session1 = VisitorSession(
            store_id=self.store_id,
            tracker_id=201,
            entry_time=s1_entry,
            exit_time=s1_exit,
            is_staff=False,
            is_converted=True,
            basket_value=1250.00
        )
        self.db.add(session1)
        self.db.commit()

        e1 = VisitorEvent(session_id=session1.id, camera_id=self.camera_id, event_type="ZONE_ENTER", zone_name="Apparel Zone", timestamp=s1_entry)
        e2 = VisitorEvent(session_id=session1.id, camera_id=self.camera_id, event_type="ZONE_EXIT", zone_name="Apparel Zone", dwell_duration=120.0, timestamp=s1_entry + timedelta(minutes=2))
        e3 = VisitorEvent(session_id=session1.id, camera_id=self.camera_id, event_type="BILLING_QUEUE_JOIN", zone_name="Billing Queue Zone", timestamp=s1_entry + timedelta(minutes=5))
        e4 = VisitorEvent(session_id=session1.id, camera_id=self.camera_id, event_type="ZONE_EXIT", zone_name="Billing Queue Zone", dwell_duration=80.0, timestamp=s1_entry + timedelta(minutes=7))
        self.db.add_all([e1, e2, e3, e4])

        # Customer Session 2: Entered 15m ago, currently live in-store, browsed Cosmetics
        s2_entry = datetime.utcnow() - timedelta(minutes=15)
        session2 = VisitorSession(
            store_id=self.store_id,
            tracker_id=202,
            entry_time=s2_entry,
            exit_time=None, # Live visitor
            is_staff=False,
            is_converted=False
        )
        self.db.add(session2)
        self.db.commit()

        e5 = VisitorEvent(session_id=session2.id, camera_id=self.camera_id, event_type="ZONE_ENTER", zone_name="Cosmetics Zone", timestamp=s2_entry)
        self.db.add(e5)

        # Staff Session (to be ignored in customer metrics)
        s3_entry = datetime.utcnow() - timedelta(minutes=60)
        session3 = VisitorSession(
            store_id=self.store_id,
            tracker_id=901,
            entry_time=s3_entry,
            exit_time=None,
            is_staff=True,
            staff_exclusion_reason="uniform_color"
        )
        self.db.add(session3)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(bind=test_engine)

    def test_calculate_metrics(self):
        """Verifies calculated shopper count, live shopper count, and dwell durations."""
        start_time = datetime.utcnow() - timedelta(hours=2)
        end_time = datetime.utcnow() + timedelta(hours=1)
        
        metrics = calculate_metrics(self.store_id, self.db, start_time, end_time)

        self.assertEqual(metrics["unique_visitors"], 2)  # ignores staff
        self.assertEqual(metrics["live_visitor_count"], 1)  # only session 2 has exit_time=None
        self.assertAlmostEqual(metrics["average_dwell_time_seconds"], 600.0, places=1) # session 1 stayed 10 mins (600s)
        self.assertAlmostEqual(metrics["average_queue_dwell_seconds"], 80.0, places=1)

    def test_calculate_funnel(self):
        """Verifies customer shopping progression stages count."""
        start_time = datetime.utcnow() - timedelta(hours=2)
        end_time = datetime.utcnow() + timedelta(hours=1)
        
        funnel = calculate_conversion_funnel(self.store_id, self.db, start_time, end_time)
        
        # Stages are: Entry -> Browsing -> Queue -> Purchase
        self.assertEqual(funnel[0]["count"], 2)  # Entered: session1, session2
        self.assertEqual(funnel[1]["count"], 2)  # Browsed: session1 (Apparel), session2 (Cosmetics)
        self.assertEqual(funnel[2]["count"], 1)  # Queue: session1
        self.assertEqual(funnel[3]["count"], 1)  # Purchase: session1

    def test_calculate_heatmap(self):
        """Verifies that heatmap metrics register zone visits correctly."""
        start_time = datetime.utcnow() - timedelta(hours=2)
        end_time = datetime.utcnow() + timedelta(hours=1)
        
        heatmap = calculate_zone_heatmap(self.store_id, self.db, start_time, end_time)
        
        # Verify Apparel Zone visits
        apparel_item = next((item for item in heatmap if item["zone"] == "Apparel Zone"), None)
        self.assertIsNotNone(apparel_item)
        self.assertEqual(apparel_item["visit_count"], 1)
        self.assertAlmostEqual(apparel_item["avg_dwell_seconds"], 120.0, places=1)

        # Verify Cosmetics Zone visits
        cosmetics_item = next((item for item in heatmap if item["zone"] == "Cosmetics Zone"), None)
        self.assertIsNotNone(cosmetics_item)
        self.assertEqual(cosmetics_item["visit_count"], 1)

if __name__ == "__main__":
    unittest.main()
