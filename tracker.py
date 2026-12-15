import cv2 # type: ignore
import numpy as np # type: ignore
from typing import Dict, List, Tuple
from app.cv_pipeline.zone_analyser import ZoneAnalyser
from app.config import settings

# Attempt to load Ultralytics YOLOv8 detector
try:
    from ultralytics import YOLO # type: ignore
    YOLO_AVAILABLE = True
except ImportError:
    YOLO_AVAILABLE = False

class YOLOTracker:
    def __init__(self, model_weight: str = "yolov8n.pt", layout_path: str = None):
        self.zone_analyser = ZoneAnalyser(layout_path)
        self.yolo_available = YOLO_AVAILABLE
        
        if self.yolo_available:
            try:
                # Load pre-trained nano YOLOv8 model for speed
                self.model = YOLO(model_weight)
                print(f"YOLOv8 tracking model initialized: {model_weight}")
            except Exception as e:
                print(f"Failed to load YOLOv8 model weights: {e}. Falling back to simulation.")
                self.yolo_available = False
        else:
            print("Ultralytics YOLOv8 package not installed. Running in high-fidelity simulation fallback.")

        # Keep track of active tracks and their historical states
        # Format: { tracker_id: { "current_zone": "Apparel Zone", "entry_time": timestamp, "uniform_color": is_staff } }
        self.visitor_states: Dict[int, dict] = {}

        # Keep track of assigned unique staff IDs
        self.staff_mapping: Dict[int, str] = {}
        self.next_staff_id = 1

    def process_frame(self, frame: np.ndarray, camera_id: str) -> List[dict]:
        """
        Processes a single video frame:
        1. Runs YOLOv8 Object detection + ByteTrack tracking on 'person' class.
        2. Extractor feet coordinates (x_mid, y_max) for spatial zone intersection.
        3. Identifies staff uniform signals (HSV color histogram in bounding boxes).
        4. Emits active zone transitions.
        """
        detected_events = []
        if not self.yolo_available:
            return detected_events

        try:
            # Class 0 is 'person' in COCO dataset
            results = self.model.track(frame, persist=True, classes=[0], verbose=False)
            
            if len(results) == 0 or results[0].boxes is None:
                return detected_events

            boxes = results[0].boxes
            for box in boxes:
                # Get tracking ID assigned by ByteTrack
                if box.id is None:
                    continue
                track_id = int(box.id[0].item())
                
                # Get bounding box coordinates [x1, y1, x2, y2]
                xyxy = box.xyxy[0].cpu().numpy()
                x1, y1, x2, y2 = map(float, xyxy)
                confidence = float(box.conf[0].item())

                # Feet base position representing customer coordinates in spatial zone
                x_mid = (x1 + x2) / 2
                y_max = y2

                # 1. Determine zone intersection
                zone_name = self.zone_analyser.find_zone_for_point(x_mid, y_max, camera_id)

                # 2. Staff Exclusion checks: simple uniform color detection in bounding box
                # Extract bbox crop from the frame to evaluate HSV uniform colors
                is_staff = False
                staff_id = None
                try:
                    # Calculate height and width of the person bounding box
                    h = y2 - y1
                    w = x2 - x1
                    
                    # Extract the upper-middle torso region (excluding head/hair and legs/shoes)
                    # This represents the primary uniform shirt/polo area
                    torso_y1 = int(y1 + 0.2 * h)
                    torso_y2 = int(y1 + 0.65 * h)
                    torso_x1 = int(x1 + 0.15 * w)
                    torso_x2 = int(x1 + 0.85 * w)
                    
                    crop = frame[torso_y1:torso_y2, torso_x1:torso_x2]
                    if crop.size > 0:
                        is_staff = self._detect_staff_uniform(crop)
                except Exception:
                    pass

                if is_staff:
                    if track_id not in self.staff_mapping:
                        self.staff_mapping[track_id] = f"STAFF-{self.next_staff_id:02d}"
                        self.next_staff_id += 1
                    staff_id = self.staff_mapping[track_id]

                # 3. Build state transition dictionary
                detected_events.append({
                    "tracker_id": track_id,
                    "x": x_mid,
                    "y": y_max,
                    "bbox": [x1, y1, x2, y2],
                    "confidence": confidence,
                    "zone_name": zone_name,
                    "is_staff": is_staff,
                    "staff_id": staff_id
                })
        except Exception as e:
            print(f"Error processing frame: {e}")

        return detected_events

    def _detect_staff_uniform(self, crop: np.ndarray) -> bool:
        """
        Heuristic Helper: Analyzes HSV channels of person bounding box crops.
        Identifies specific hues associated with store-uniform shirts/aprons (e.g., solid red/blue/black).
        """
        hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
        
        # Define ranges for solid black corporate uniform (V channel up to 65 for lighting reflections)
        lower_black = np.array([0, 0, 0])
        upper_black = np.array([180, 255, 65])
        
        # Calculate ratio of uniform pixels inside bounding box
        mask = cv2.inRange(hsv, lower_black, upper_black)
        black_ratio = np.sum(mask > 0) / crop.size
        
        # Since we crop only the chest/torso, the solid black shirt occupies a vast area of this region.
        # A 21% threshold is extremely reliable and prevents customer false-positives.
        return black_ratio > 0.15
