import time
import datetime
import random
import requests
from app.config import settings

# Global configurations
API_URL = f"{settings.API_BASE_URL}/events/ingest"
STORE_ID = settings.STORE_ID

# Bounding box centers in the coordinate system of store_layout.json
ZONE_COORDINATES = {
    "Entry Zone": (450, 940),
    "Apparel Zone": (500, 350),
    "Cosmetics Zone": (1400, 350),
    "Footwear Zone": (500, 820),
    "Billing Queue Zone": (1250, 825),
    "Billing Desk": (1670, 825),
    "Outside": (50, 1000)
}

CAMERA_MAP = {
    "Entry Zone": "c1f8a2b3-e5d4-4a6c-9c7f-0b1a2c3d4e5f",
    "Apparel Zone": "c2f8a2b3-e5d4-4a6c-9c7f-0b1a2c3d4e6f",
    "Cosmetics Zone": "c2f8a2b3-e5d4-4a6c-9c7f-0b1a2c3d4e6f",
    "Footwear Zone": "c2f8a2b3-e5d4-4a6c-9c7f-0b1a2c3d4e6f",
    "Billing Queue Zone": "c3f8a2b3-e5d4-4a6c-9c7f-0b1a2c3d4e7f",
    "Billing Desk": "c3f8a2b3-e5d4-4a6c-9c7f-0b1a2c3d4e7f",
    "Outside": "c1f8a2b3-e5d4-4a6c-9c7f-0b1a2c3d4e5f"
}

class SimulatedVisitor:
    def __init__(self, tracker_id: int):
        self.tracker_id = tracker_id
        self.is_staff = random.random() < 0.08  # 8% chance to be staff member
        
        # Decide browsing path
        if self.is_staff:
            # Staff visits multiple zones and stays
            self.path = ["Entry Zone", "Apparel Zone", "Footwear Zone", "Cosmetics Zone", "Apparel Zone"]
            self.dwell_times = [5, 40, 50, 30, 100]
        else:
            # Standard shopper
            self.path = ["Entry Zone"]
            self.dwell_times = [3]
            
            # Select 1-3 browsing zones
            browsing_choices = ["Apparel Zone", "Cosmetics Zone", "Footwear Zone"]
            num_zones = random.randint(1, 3)
            selected_zones = random.sample(browsing_choices, num_zones)
            
            for zone in selected_zones:
                self.path.append(zone)
                self.dwell_times.append(random.randint(10, 35)) # seconds
                
            # Decisions: Join Queue?
            if random.random() < 0.75: # 75% join queue
                self.path.append("Billing Queue Zone")
                self.dwell_times.append(random.randint(12, 30))
                
                # Decisions: Purchase or Abandon?
                if random.random() < 0.88: # 88% buy
                    self.path.append("Billing Desk")
                    self.dwell_times.append(random.randint(8, 15))
                else: # 12% abandon queue
                    self.path.append("Outside")
                    self.dwell_times.append(3)
                    
            self.path.append("Outside")
            self.dwell_times.append(3)

        self.current_step = 0
        self.zone_entry_time: datetime.datetime | None = None
        self.in_store = False

    def tick(self, current_time: datetime.datetime) -> list:
        """Runs visitor simulation step and returns events to emit."""
        events_to_emit = []
        
        if self.current_step >= len(self.path):
            return events_to_emit

        current_zone = self.path[self.current_step]
        camera_id = CAMERA_MAP.get(current_zone, "c1f8a2b3-e5d4-4a6c-9c7f-0b1a2c3d4e5f")
        x, y = ZONE_COORDINATES.get(current_zone, (100, 100))

        # Handle visitor entry/spawning
        if not self.in_store:
            self.in_store = True
            self.zone_entry_time = current_time
            # Emit ENTRY event
            events_to_emit.append({
                "store_id": STORE_ID,
                "camera_id": camera_id,
                "tracker_id": self.tracker_id,
                "event_type": "ENTRY",
                "zone_name": None,
                "timestamp": current_time,
                "metadata_json": {
                    "confidence": 0.95,
                    "bbox": [x-20, y-50, x+20, y+50],
                    "staff_signals": {"uniform_color_detected": self.is_staff}
                }
            })
            
            # Emit first ZONE_ENTER
            events_to_emit.append({
                "store_id": STORE_ID,
                "camera_id": camera_id,
                "tracker_id": self.tracker_id,
                "event_type": "ZONE_ENTER",
                "zone_name": current_zone,
                "timestamp": current_time,
                "metadata_json": {}
            })
            
            return events_to_emit

        # Check if dwell time in current zone is finished
        if self.zone_entry_time is None:
            self.zone_entry_time = current_time
        elapsed = (current_time - self.zone_entry_time).total_seconds()
        if elapsed >= self.dwell_times[self.current_step]:
            # Exit current zone
            events_to_emit.append({
                "store_id": STORE_ID,
                "camera_id": camera_id,
                "tracker_id": self.tracker_id,
                "event_type": "ZONE_EXIT",
                "zone_name": current_zone,
                "dwell_duration": elapsed,
                "timestamp": current_time,
                "metadata_json": {}
            })

            # Check special events
            if current_zone == "Billing Queue Zone":
                next_zone = self.path[self.current_step + 1] if self.current_step + 1 < len(self.path) else None
                if next_zone == "Outside":
                    # Abandoned the queue!
                    events_to_emit.append({
                        "store_id": STORE_ID,
                        "camera_id": camera_id,
                        "tracker_id": self.tracker_id,
                        "event_type": "BILLING_QUEUE_ABANDON",
                        "zone_name": "Billing Queue Zone",
                        "dwell_duration": elapsed,
                        "timestamp": current_time,
                        "metadata_json": {}
                    })

            # Advance step
            self.current_step += 1
            self.zone_entry_time = current_time

            if self.current_step < len(self.path):
                next_zone = self.path[self.current_step]
                next_camera_id = CAMERA_MAP.get(next_zone, "c1f8a2b3-e5d4-4a6c-9c7f-0b1a2c3d4e5f")
                
                # Enter next zone
                events_to_emit.append({
                    "store_id": STORE_ID,
                    "camera_id": next_camera_id,
                    "tracker_id": self.tracker_id,
                    "event_type": "ZONE_ENTER",
                    "zone_name": next_zone,
                    "timestamp": current_time,
                    "metadata_json": {}
                })

                if next_zone == "Billing Queue Zone":
                    events_to_emit.append({
                        "store_id": STORE_ID,
                        "camera_id": next_camera_id,
                        "tracker_id": self.tracker_id,
                        "event_type": "BILLING_QUEUE_JOIN",
                        "zone_name": next_zone,
                        "timestamp": current_time,
                        "metadata_json": {}
                    })

            else:
                # Finished path - EXIT the store
                events_to_emit.append({
                    "store_id": STORE_ID,
                    "camera_id": camera_id,
                    "tracker_id": self.tracker_id,
                    "event_type": "EXIT",
                    "zone_name": None,
                    "timestamp": current_time,
                    "metadata_json": {}
                })
                
        return events_to_emit

def send_to_api(event: dict):
    """Encodes and streams simulation payload to FastAPI."""
    payload = {
        "store_id": event["store_id"],
        "camera_id": event["camera_id"],
        "tracker_id": event["tracker_id"],
        "event_type": event["event_type"],
        "zone_name": event["zone_name"],
        "dwell_duration": event.get("dwell_duration"),
        "timestamp": event["timestamp"].isoformat(),
        "metadata_json": event.get("metadata_json")
    }
    
    headers = {"X-API-Key": settings.API_KEY}
    try:
        r = requests.post(API_URL, json=payload, headers=headers, timeout=5)
        if r.status_code == 201:
            print(f"[Sim] Tracker {event['tracker_id']} -> {event['event_type']} in {event['zone_name']}")
        else:
            print(f"[Sim Error] Code {r.status_code}: {r.text}")
    except Exception as e:
        print(f"[Sim connection failed]: {e}. Make sure FastAPI is running at {API_URL}")

def run_simulation(num_visitors: int = 50):
    print("====================================================")
    print("  Starting Store Intelligence CCTV Flow Simulator")
    print("====================================================")
    print(f"Target Store ID: {STORE_ID}")
    print(f"FastAPI Target Ingest: {API_URL}")
    print("Simulating active store foot traffic. Press Ctrl+C to terminate.")
    print("----------------------------------------------------\n")

    simulated_visitors = []
    tracker_id_counter = 100
    start_time = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)

    while True:
        current_time = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
        
        # 1. Randomly spawn new shoppers if active count is low
        active_shoppers = [v for v in simulated_visitors if v.current_step < len(v.path)]
        if len(active_shoppers) < 8 and random.random() < 0.25:
            tracker_id_counter += 1
            new_visitor = SimulatedVisitor(tracker_id_counter)
            simulated_visitors.append(new_visitor)
            print(f"[Sim] Spawned visitor {tracker_id_counter} (Staff: {new_visitor.is_staff})")

        # 2. Tick all active visitors
        for vis in simulated_visitors:
            events = vis.tick(current_time)
            for event in events:
                send_to_api(event)

        # Remove finished visitors to save memory
        simulated_visitors = [v for v in simulated_visitors if v.current_step < len(v.path)]
        
        time.sleep(1.0) # Tick rate

if __name__ == "__main__":
    run_simulation()
