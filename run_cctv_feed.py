import os
import sys
import cv2
import argparse

# Dynamic path resolution: Add project root to Python search path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.append(PROJECT_ROOT)

from app.cv_pipeline.tracker import YOLOTracker
from app.cv_pipeline.event_emitter import EventEmitter
from app.config import settings

# ---------------------------------------------------------
# CCTV Cameras & Video Footages Mapping
# ---------------------------------------------------------
# Define the 5 video files here. Place your .mp4 clips in the 'videos/'
# folder or set the VIDEO_DIR environment variable.
VIDEO_DIR = settings.VIDEO_DIR

CAMERAS = {
    "c1f8a2b3-e5d4-4a6c-9c7f-0b1a2c3d4e5f": {
        "name": "Entry Camera (Footage 1)",
        "source": os.path.join(VIDEO_DIR, "CAM 3.mp4"),
        "type": "entry"
    },
    "c2f8a2b3-e5d4-4a6c-9c7f-0b1a2c3d4e6f": {
        "name": "Store Floor Camera (Footage 2)",
        "source": os.path.join(VIDEO_DIR, "CAM 1.mp4"),
        "type": "floor"
    },
    "c3f8a2b3-e5d4-4a6c-9c7f-0b1a2c3d4e7f": {
        "name": "Billing Camera (Footage 3)",
        "source": os.path.join(VIDEO_DIR, "CAM 2.mp4"),
        "type": "billing"
    },
    "c4f8a2b3-e5d4-4a6c-9c7f-0b1a2c3d4e8f": {
        "name": "Promo Zone Camera (Footage 4)",
        "source": os.path.join(VIDEO_DIR, "CAM 4.mp4"),
        "type": "floor"
    },
    "c5f8a2b3-e5d4-4a6c-9c7f-0b1a2c3d4e9f": {
        "name": "Exit Camera (Footage 5)",
        "source": os.path.join(VIDEO_DIR, "CAM 5.mp4"),
        "type": "exit"
    }
}

STORE_ID = settings.STORE_ID
LAYOUT_PATH = settings.LAYOUT_FILE_PATH
API_URL = f"{settings.API_BASE_URL}/events/ingest"

def run_camera_feed(camera_key: str, show_preview: bool = True):
    if camera_key not in CAMERAS:
        print(f"[Error] Camera ID/Key '{camera_key}' not found in configuration.")
        print(f"Available keys: {list(CAMERAS.keys())}")
        return

    cam_info = CAMERAS[camera_key]
    source_path = os.path.join(PROJECT_ROOT, cam_info["source"])
    
    print("====================================================")
    print(f" Starting CV Ingestion for: {cam_info['name']}")
    print(f" Source Video File: {source_path}")
    print(f" Target Endpoint: {API_URL}")
    print("====================================================")

    if not os.path.exists(source_path):
        print(f"[Warning] Video file '{source_path}' does not exist yet!")
        print("Please place your footage in the 'videos/' folder with the correct filename.")
        return

    # Initialize components
    tracker = YOLOTracker(model_weight="yolov8n.pt", layout_path=LAYOUT_PATH)
    emitter = EventEmitter(api_url=API_URL)

    # Initialize OpenCV capture
    cap = cv2.VideoCapture(source_path)
    if not cap.isOpened():
        print(f"[Error] Could not open video file: {source_path}")
        return

    frame_count = 0
    try:
        while cap.isOpened():
            ret, frame = cap.read()
            if not ret:
                print("[Info] Finished processing video stream.")
                break

            frame_count += 1
            # Skip frames to optimize performance (process every 3rd frame)
            if frame_count % 3 != 0:
                continue

            # Resize frame to layout specifications (1920x1080)
            frame_resized = cv2.resize(frame, (1920, 1080))

            # Run YOLOv8 Object Detection and ByteTrack Multi-Object tracking
            detections = tracker.process_frame(frame_resized, camera_id=camera_key)

            # Map tracker coordinates into store_layout.json polygons & emit events
            emitter.update_tracks(detections, camera_id=camera_key, store_id=STORE_ID)

            # Draw visual tracking boxes on preview screen
            if show_preview:
                for det in detections:
                    x1, y1, x2, y2 = det["bbox"]
                    track_id = det["tracker_id"]
                    zone = det["zone_name"] or "Unknown"
                    is_staff = det["is_staff"]
                    staff_id = det.get("staff_id")

                    # Bounding Box color coding
                    box_color = (0, 0, 255) if is_staff else (0, 255, 0)
                    
                    # Draw
                    cv2.rectangle(frame_resized, (int(x1), int(y1)), (int(x2), int(y2)), box_color, 2)
                    display_id = staff_id if (is_staff and staff_id) else f"ID: {track_id}"
                    cv2.putText(frame_resized, f"{display_id} ({zone})",
                                (int(x1), int(y1) - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.6, box_color, 2)

                # Display the processing preview
                preview_window = f"Active Processing: {cam_info['name']}"
                cv2.imshow(preview_window, cv2.resize(frame_resized, (960, 540)))
                
                # Press 'q' to stop execution early
                if cv2.waitKey(1) & 0xFF == ord('q'):
                    print("[Info] Terminated early by user.")
                    break

    except KeyboardInterrupt:
        print("[Info] Interrupted by user.")
    finally:
        cap.release()
        cv2.destroyAllWindows()
        print(f"[*] Completed processing for {cam_info['name']}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run CCTV Ingestion Pipeline on Video Footage")
    parser.add_argument(
        "--camera",
        type=str,
        default="c1f8a2b3-e5d4-4a6c-9c7f-0b1a2c3d4e5f",
        help="The camera ID key to run. Supported: c1... (entry), c2... (floor), c3... (billing), etc."
    )
    parser.add_argument(
        "--no-preview",
        action="store_true",
        help="Disable OpenCV real-time visualizer window"
    )
    
    args = parser.parse_args()
    
    run_camera_feed(camera_key=args.camera, show_preview=not args.no_preview)
