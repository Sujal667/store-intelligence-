import os
import sys
import cv2 # type: ignore
import argparse
import time

# Resolve project root dynamically to ensure app modules import correctly
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.append(PROJECT_ROOT)

from app.cv_pipeline.tracker import YOLOTracker
from app.cv_pipeline.event_emitter import EventEmitter
from app.config import settings

STORE_ID = settings.STORE_ID

def run_detection(video_path: str, camera_id: str, layout_path: str, api_url: str, show_preview: bool, frame_step: int):
    print("====================================================")
    print("      CCTV Ingestion & Object Tracking Pipeline     ")
    print("====================================================")
    print(f" Source Video  : {video_path}")
    print(f" Camera Key ID : {camera_id}")
    print(f" Layout Config : {layout_path}")
    print(f" API Endpoint  : {api_url}")
    print(f" Preview Mode  : {'Enabled' if show_preview else 'Disabled'}")
    print(f" Frame Step    : Process every {frame_step}th frame")
    print("====================================================")

    if not os.path.exists(video_path):
        print(f"[-] Error: Video file '{video_path}' does not exist.")
        sys.exit(1)

    # Initialize YOLOv8 Tracker and Event Ingestion FSM Emitter
    tracker = YOLOTracker(model_weight="yolov8n.pt", layout_path=layout_path)
    emitter = EventEmitter(api_url=api_url)

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        print(f"[-] Error: Could not open video file: {video_path}")
        sys.exit(1)

    frame_count = 0
    start_time = time.time()

    try:
        while cap.isOpened():
            ret, frame = cap.read()
            if not ret:
                break

            frame_count += 1
            if frame_count % frame_step != 0:
                continue

            # Standardize frame resolution to layout bounds (1920x1080)
            frame_resized = cv2.resize(frame, (1920, 1080))

            # Execute YOLOv8 person tracking and torso classification
            detections = tracker.process_frame(frame_resized, camera_id=camera_id)

            # Ingest events (ENTRY, ZONE_ENTER, ZONE_EXIT, queue join, queue abandon)
            emitter.update_tracks(detections, camera_id=camera_id, store_id=STORE_ID)

            # Render visual overlays for manual testing
            if show_preview:
                for det in detections:
                    x1, y1, x2, y2 = det["bbox"]
                    track_id = det["tracker_id"]
                    zone = det["zone_name"] or "Outside"
                    is_staff = det["is_staff"]
                    staff_id = det.get("staff_id")

                    # Draw red bounding box for staff, green for customer
                    box_color = (0, 0, 255) if is_staff else (0, 255, 0)
                    cv2.rectangle(frame_resized, (int(x1), int(y1)), (int(x2), int(y2)), box_color, 2)

                    label = staff_id if (is_staff and staff_id) else f"CUSTOMER ID: {track_id}"
                    cv2.putText(frame_resized, f"{label} ({zone})", (int(x1), int(y1) - 10),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.6, box_color, 2)

                preview_title = f"Tracking Camera: {camera_id[:8]}"
                cv2.imshow(preview_title, cv2.resize(frame_resized, (960, 540)))

                if cv2.waitKey(1) & 0xFF == ord('q'):
                    print("[*] Processing terminated early by user.")
                    break

    except KeyboardInterrupt:
        print("[*] Processing interrupted.")
    finally:
        cap.release()
        cv2.destroyAllWindows()
        elapsed = time.time() - start_time
        processed_frames = frame_count // frame_step
        print("----------------------------------------------------")
        print(" CCTV Processing Loop Completed!")
        print(f" Processed {processed_frames} frames in {elapsed:.1f} seconds ({processed_frames / elapsed:.1f} FPS).")
        print("----------------------------------------------------")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run YOLOv8 Person Detection and Ingestion Pipeline on Video Clip")
    parser.add_argument("--video", type=str, required=True, help="Path to input video file")
    parser.add_argument("--camera-id", type=str, default="c1f8a2b3-e5d4-4a6c-9c7f-0b1a2c3d4e5f", help="Unique target Camera UUID")
    parser.add_argument("--layout", type=str, default=os.path.join(PROJECT_ROOT, "store_layout.json"), help="Path to store_layout.json config")
    parser.add_argument("--api-url", type=str, default=f"{settings.API_BASE_URL}/events/ingest", help="FastAPI events ingestion endpoint")
    parser.add_argument("--no-preview", action="store_true", help="Disable OpenCV real-time visualizer window")
    parser.add_argument("--frame-step", type=int, default=4, help="Frequency of frames to process (e.g. process every 4th frame)")

    args = parser.parse_args()

    run_detection(
        video_path=args.video,
        camera_id=args.camera_id,
        layout_path=args.layout,
        api_url=args.api_url,
        show_preview=not args.no_preview,
        frame_step=args.frame_step
    )
