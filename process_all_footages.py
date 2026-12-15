import os
import sys
import cv2
import time

# Dynamic path resolution: Add project root to Python search path
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.append(PROJECT_ROOT)

from app.cv_pipeline.tracker import YOLOTracker
from app.cv_pipeline.event_emitter import EventEmitter
from app.config import settings
from app.database import SessionLocal
from app.models import VisitorEvent, VisitorSession

VIDEO_DIR = settings.VIDEO_DIR

CAMERAS = {
    "c1f8a2b3-e5d4-4a6c-9c7f-0b1a2c3d4e5f": {
        "name": "Entry Camera (CAM 3)",
        "source": os.path.join(VIDEO_DIR, "CAM 3.mp4"),
        "type": "entry"
    },
    "c2f8a2b3-e5d4-4a6c-9c7f-0b1a2c3d4e6f": {
        "name": "Store Floor Camera (CAM 1)",
        "source": os.path.join(VIDEO_DIR, "CAM 1.mp4"),
        "type": "floor"
    },
    "c3f8a2b3-e5d4-4a6c-9c7f-0b1a2c3d4e7f": {
        "name": "Billing Camera (CAM 2)",
        "source": os.path.join(VIDEO_DIR, "CAM 2.mp4"),
        "type": "billing"
    }
}

STORE_ID = settings.STORE_ID
LAYOUT_PATH = settings.LAYOUT_FILE_PATH
API_URL = f"{settings.API_BASE_URL}/events/ingest"

def reset_db_sessions():
    """Clear old visitor session and event data for a clean slate."""
    print("[Batch Processor] Clearing old database visitor sessions and events...")
    db = SessionLocal()
    try:
        db.query(VisitorEvent).delete()
        db.query(VisitorSession).delete()
        db.commit()
        print("[Batch Processor] Database cleared successfully.")
    except Exception as e:
        db.rollback()
        print(f"[Batch Processor Warning] Failed to clear DB: {e}")
    finally:
        db.close()

def process_video(camera_key: str, info: dict):
    source_path = info["source"]
    name = info["name"]
    
    print("\n" + "="*60)
    print(f" Processing Camera: {name}")
    print(f" Source Video: {source_path}")
    print("="*60)
    
    if not os.path.exists(source_path):
        print(f"[Error] Video file '{source_path}' does not exist.")
        return
        
    tracker = YOLOTracker(model_weight="yolov8n.pt", layout_path=LAYOUT_PATH)
    emitter = EventEmitter(api_url=API_URL)
    
    cap = cv2.VideoCapture(source_path)
    if not cap.isOpened():
        print(f"[Error] Could not open video file: {source_path}")
        return
        
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    print(f"Total Video Frames: {total_frames}")
    
    frame_count = 0
    processed_count = 0
    start_time = time.time()
    
    # Process every 25th frame (roughly 1 frame per second at 25-30fps)
    # This captures visitor presence and dwells while finishing in seconds.
    frame_step = 25
    
    try:
        while cap.isOpened():
            ret, frame = cap.read()
            if not ret:
                break
                
            frame_count += 1
            if frame_count % frame_step != 0:
                continue
                
            processed_count += 1
            # Resize frame to standard
            frame_resized = cv2.resize(frame, (1920, 1080))
            
            # Run YOLO detection & tracking
            detections = tracker.process_frame(frame_resized, camera_id=camera_key)
            
            # Update tracks and emit to API
            emitter.update_tracks(detections, camera_id=camera_key, store_id=STORE_ID)
            
            if processed_count % 10 == 0:
                pct = (frame_count / total_frames) * 100
                print(f"  Progress: {pct:.1f}% ({frame_count}/{total_frames} frames processed)...")
                
    except KeyboardInterrupt:
        print("[Info] Interrupted by user.")
    finally:
        cap.release()
        duration = time.time() - start_time
        print(f"Finished processing {name}.")
        print(f"Processed {processed_count} frames in {duration:.1f} seconds ({processed_count/duration:.1f} FPS).")

def main():
    # 1. Reset old data
    reset_db_sessions()
    
    # 2. Seed basic store configuration if not already seeded
    print("[Batch Processor] Seeding database configurations...")
    import subprocess
    subprocess.run([sys.executable, "-m", "app.scripts.seed_db"])
    
    # 3. Process video feeds sequentially
    for camera_key, info in CAMERAS.items():
        process_video(camera_key, info)
        
    print("\n" + "="*60)
    print(" BATCH CCTV PROCESSING COMPLETED!")
    print(" All metrics have been emitted to the backend database.")
    print(" Open your dashboard http://localhost:8501 to see the live updates!")
    print("="*60)

if __name__ == "__main__":
    main()
