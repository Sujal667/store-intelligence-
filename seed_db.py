import json
import datetime
from sqlalchemy.orm import Session
from app.database import engine, SessionLocal, Base
from app.models import Store, Camera, Zone, VisitorSession, VisitorEvent
from app.config import settings

def seed_database():
    print("Initializing Database Seeding...")
    # Ensure tables are created
    Base.metadata.create_all(bind=engine)
    
    db: Session = SessionLocal()
    
    try:
        # Load store_layout.json
        with open(settings.LAYOUT_FILE_PATH, "r") as f:
            layout = json.load(f)
            
        store_id = layout["store_id"]
        store_name = layout["store_name"]
        
        # 1. Seed Store
        store = db.query(Store).filter(Store.id == store_id).first()
        if not store:
            store = Store(id=store_id, name=store_name, location="City Flagship Mall")
            db.add(store)
            db.commit()
            db.refresh(store)
            print(f"Seeded Store: {store_name} ({store_id})")
        else:
            print(f"Store already exists: {store_name}")

        # 2. Seed Cameras & Zones
        for cam_data in layout["cameras"]:
            camera_id = cam_data["camera_id"]
            camera = db.query(Camera).filter(Camera.id == camera_id).first()
            
            if not camera:
                camera = Camera(
                    id=camera_id,
                    store_id=store_id,
                    name=cam_data["name"],
                    camera_type=cam_data["type"],
                    rtsp_url=f"rtsp://192.168.1.100/stream_{cam_data['type']}"
                )
                db.add(camera)
                db.commit()
                db.refresh(camera)
                print(f"Seeded Camera: {camera.name}")
            
            # Seed zones for this camera
            for zone_data in cam_data["zones"]:
                zone_name = zone_data["name"]
                zone = db.query(Zone).filter(Zone.store_id == store_id, Zone.name == zone_name).first()
                if not zone:
                    zone = Zone(
                        store_id=store_id,
                        name=zone_name,
                        polygon_coordinates=zone_data["polygon"]
                    )
                    db.add(zone)
                    db.commit()
                    print(f"  Seeded Zone: {zone_name}")

        # 3. Seed Historical Demo Sessions (To populate the dashboard charts immediately)
        active_sessions = db.query(VisitorSession).filter(VisitorSession.store_id == store_id).count()
        if active_sessions < 5:
            print("Seeding sample historical visitor sessions and events...")
            # We seed some sample sessions spread across today
            base_time = datetime.datetime.utcnow() - datetime.timedelta(hours=6)
            
            # Helper to create session and entry/browsing/checkout events
            visitors_data = [
                {"tracker_id": 10, "is_staff": False, "duration": 15, "zones": ["Apparel Zone", "Billing Queue Zone", "Billing Desk"], "converted": True, "value": 45.99},
                {"tracker_id": 11, "is_staff": False, "duration": 35, "zones": ["Cosmetics Zone", "Billing Queue Zone", "Billing Desk"], "converted": True, "value": 120.50},
                {"tracker_id": 12, "is_staff": True, "duration": 240, "zones": ["Apparel Zone", "Footwear Zone", "Cosmetics Zone"], "converted": False, "value": 0.0}, # Staff
                {"tracker_id": 13, "is_staff": False, "duration": 8, "zones": ["Footwear Zone"], "converted": False, "value": 0.0}, # Non-purchase
                {"tracker_id": 14, "is_staff": False, "duration": 20, "zones": ["Apparel Zone", "Billing Queue Zone"], "converted": False, "value": 0.0}, # Queue abandonment
            ]
            
            for index, vis in enumerate(visitors_data):
                entry_dt = base_time + datetime.timedelta(minutes=index * 30)
                exit_dt = entry_dt + datetime.timedelta(minutes=vis["duration"])
                
                session = VisitorSession(
                    store_id=store_id,
                    tracker_id=vis["tracker_id"],
                    entry_time=entry_dt,
                    exit_time=exit_dt,
                    is_staff=vis["is_staff"],
                    staff_exclusion_reason="uniform_color" if vis["is_staff"] else None,
                    staff_id="STAFF-01" if vis["is_staff"] else None,
                    is_converted=vis["converted"],
                    basket_value=vis["value"]
                )
                db.add(session)
                db.commit()
                db.refresh(session)
                
                # Emit ENTRY
                db.add(VisitorEvent(
                    session_id=session.id,
                    event_type="ENTRY",
                    timestamp=entry_dt
                ))
                
                # Zone Transitions
                zone_time = entry_dt
                for zone in vis["zones"]:
                    zone_enter = zone_time + datetime.timedelta(minutes=2)
                    zone_exit = zone_enter + datetime.timedelta(minutes=5)
                    
                    db.add(VisitorEvent(
                        session_id=session.id,
                        event_type="ZONE_ENTER",
                        zone_name=zone,
                        timestamp=zone_enter
                    ))
                    
                    if zone == "Billing Queue Zone":
                        db.add(VisitorEvent(
                            session_id=session.id,
                            event_type="BILLING_QUEUE_JOIN",
                            zone_name=zone,
                            timestamp=zone_enter
                        ))
                        if vis["tracker_id"] == 14: # Abandon queue
                            db.add(VisitorEvent(
                                session_id=session.id,
                                event_type="BILLING_QUEUE_ABANDON",
                                zone_name=zone,
                                timestamp=zone_exit
                            ))

                    db.add(VisitorEvent(
                        session_id=session.id,
                        event_type="ZONE_EXIT",
                        zone_name=zone,
                        dwell_duration=300.0,
                        timestamp=zone_exit
                    ))
                    
                    zone_time = zone_exit
                
                # Emit EXIT
                db.add(VisitorEvent(
                    session_id=session.id,
                    event_type="EXIT",
                    timestamp=exit_dt
                ))
                
                db.commit()
            print("Successfully seeded historical visitors & transitions.")

        print("Seeding completed successfully!")
    except Exception as e:
        db.rollback()
        print(f"Error seeding database: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    seed_database()
