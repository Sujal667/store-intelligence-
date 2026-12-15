import requests
import datetime
from typing import Dict
from app.config import settings

class EventEmitter:
    def __init__(self, api_url: str = None):
        self.api_url = api_url or f"{settings.API_BASE_URL}/events/ingest"
        
        # Keep track of active tracks and their states:
        # Format: { tracker_id: { "current_zone": "Apparel Zone", "zone_entry_time": dt, "entry_time": dt, "joined_queue_time": dt } }
        self.track_states: Dict[int, dict] = {}

    def update_tracks(self, detections: list, camera_id: str, store_id: str):
        """
        Takes raw tracking frames outputs and updates states.
        Emits appropriate API events:
        - ENTRY
        - EXIT
        - ZONE_ENTER
        - ZONE_EXIT
        - BILLING_QUEUE_JOIN
        - BILLING_QUEUE_ABANDON
        """
        now = datetime.datetime.utcnow()
        active_ids = set()

        for det in detections:
            track_id = det["tracker_id"]
            zone_name = det["zone_name"]
            is_staff = det["is_staff"]
            staff_id = det.get("staff_id")
            active_ids.add(track_id)

            # 1. New Track Detected (ENTRY)
            if track_id not in self.track_states:
                self.track_states[track_id] = {
                    "current_zone": None,
                    "zone_entry_time": None,
                    "entry_time": now,
                    "joined_queue_time": None,
                    "camera_id": camera_id,
                    "is_staff": is_staff,
                    "staff_id": staff_id
                }
                
                # Emit ENTRY
                self._send_api_event(
                    store_id=store_id,
                    camera_id=camera_id,
                    tracker_id=track_id,
                    event_type="ENTRY",
                    zone_name=None,
                    timestamp=now,
                    metadata={"staff_signals": {"uniform_color_detected": is_staff, "staff_id": staff_id}}
                )

            state = self.track_states[track_id]
            
            # Retroactively update staff flag in local tracking state if detected later
            if is_staff:
                state["is_staff"] = True
                state["staff_id"] = staff_id
                
            is_staff_active = state["is_staff"]
            staff_id_active = state["staff_id"]
            
            old_zone = state["current_zone"]

            # 2. Zone Transition Detected
            if zone_name != old_zone:
                # 2a. Exit old zone
                if old_zone:
                    dwell = (now - state["zone_entry_time"]).total_seconds()
                    self._send_api_event(
                        store_id=store_id,
                        camera_id=camera_id,
                        tracker_id=track_id,
                        event_type="ZONE_EXIT",
                        zone_name=old_zone,
                        dwell_duration=dwell,
                        timestamp=now,
                        metadata={"staff_signals": {"uniform_color_detected": is_staff_active, "staff_id": staff_id_active}}
                    )
                    
                    # Check for Queue Abandonment
                    # If they exit the Billing Queue Zone without hitting the checkout desk
                    if old_zone == "Billing Queue Zone" and zone_name != "Billing Desk":
                        # If spent over a short dwell threshold, they abandoned the purchase
                        queue_dwell = (now - state["joined_queue_time"]).total_seconds() if state["joined_queue_time"] else 0
                        if queue_dwell > 15.0:  # Threshold representing abandonment wait
                            self._send_api_event(
                                store_id=store_id,
                                camera_id=camera_id,
                                tracker_id=track_id,
                                event_type="BILLING_QUEUE_ABANDON",
                                zone_name=old_zone,
                                dwell_duration=queue_dwell,
                                timestamp=now,
                                metadata={"staff_signals": {"uniform_color_detected": is_staff_active, "staff_id": staff_id_active}}
                            )
                            state["joined_queue_time"] = None

                # 2b. Enter new zone
                state["current_zone"] = zone_name
                state["zone_entry_time"] = now

                if zone_name:
                    self._send_api_event(
                        store_id=store_id,
                        camera_id=camera_id,
                        tracker_id=track_id,
                        event_type="ZONE_ENTER",
                        zone_name=zone_name,
                        timestamp=now,
                        metadata={"staff_signals": {"uniform_color_detected": is_staff_active, "staff_id": staff_id_active}}
                    )

                    # Trigger Queue Join
                    if zone_name == "Billing Queue Zone":
                        state["joined_queue_time"] = now
                        self._send_api_event(
                            store_id=store_id,
                            camera_id=camera_id,
                            tracker_id=track_id,
                            event_type="BILLING_QUEUE_JOIN",
                            zone_name=zone_name,
                            timestamp=now,
                            metadata={"staff_signals": {"uniform_color_detected": is_staff_active, "staff_id": staff_id_active}}
                        )

        # 3. Track Lost / Person Leaves Frame (EXIT)
        lost_ids = list(self.track_states.keys() - active_ids)
        for track_id in lost_ids:
            state = self.track_states[track_id]
            is_staff_active = state.get("is_staff", False)
            staff_id_active = state.get("staff_id")
            
            # Emit ZONE_EXIT for final zone
            if state["current_zone"]:
                dwell = (now - state["zone_entry_time"]).total_seconds()
                self._send_api_event(
                    store_id=store_id,
                    camera_id=state["camera_id"],
                    tracker_id=track_id,
                    event_type="ZONE_EXIT",
                    zone_name=state["current_zone"],
                    dwell_duration=dwell,
                    timestamp=now,
                    metadata={"staff_signals": {"uniform_color_detected": is_staff_active, "staff_id": staff_id_active}}
                )

            # Emit EXIT
            self._send_api_event(
                store_id=store_id,
                camera_id=state["camera_id"],
                tracker_id=track_id,
                event_type="EXIT",
                zone_name=None,
                timestamp=now,
                metadata={"staff_signals": {"uniform_color_detected": is_staff_active, "staff_id": staff_id_active}}
            )
            
            # Delete track state
            del self.track_states[track_id]

    def _send_api_event(
        self, store_id: str, camera_id: str, tracker_id: int, event_type: str,
        zone_name: str = None, dwell_duration: float = None, timestamp: datetime.datetime = None,
        metadata: dict = None
    ):
        """Sends HTTP request to the FastAPI Ingest endpoint."""
        payload = {
            "store_id": store_id,
            "camera_id": camera_id,
            "tracker_id": tracker_id,
            "event_type": event_type,
            "zone_name": zone_name,
            "dwell_duration": dwell_duration,
            "timestamp": timestamp.isoformat() if timestamp else datetime.datetime.utcnow().isoformat(),
            "metadata_json": metadata
        }
        
        headers = {"X-API-Key": settings.API_KEY}
        try:
            response = requests.post(self.api_url, json=payload, headers=headers, timeout=3)
            if response.status_code == 201:
                print(f"Emitted Event: {event_type} (Track: {tracker_id}) | Zone: {zone_name}")
            else:
                print(f"Failed to ingest event: {response.text}")
        except Exception as e:
            # Silent fallback if service hasn't started yet during initialization runs
            pass
