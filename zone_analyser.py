import json
from shapely.geometry import Point, Polygon
from app.config import settings

class ZoneAnalyser:
    def __init__(self, layout_path: str = None):
        if not layout_path:
            layout_path = settings.LAYOUT_FILE_PATH
            
        self.zones = {}
        self.camera_map = {}
        self.load_zones(layout_path)

    def load_zones(self, layout_path: str):
        """Loads and compiles zone polygons from store_layout.json."""
        try:
            with open(layout_path, "r") as f:
                layout = json.load(f)
                
            for cam in layout.get("cameras", []):
                cam_id = cam["camera_id"]
                self.camera_map[cam_id] = cam["name"]
                
                for zone in cam.get("zones", []):
                    zone_name = zone["name"]
                    coords = zone["polygon"]
                    
                    # Convert coordinate array into Shapely Polygon
                    if len(coords) >= 3:
                        poly = Polygon(coords)
                        self.zones[zone_name] = {
                            "polygon": poly,
                            "type": zone["type"],
                            "camera_id": cam_id
                        }
            print(f"Loaded {len(self.zones)} active zones from store layout config.")
        except Exception as e:
            print(f"Failed to load store zones: {e}")

    def find_zone_for_point(self, x: float, y: float, camera_id: str = None) -> str:
        """
        Given coordinates (x, y), returns the corresponding zone name.
        Optionally filters zones matching a specific camera ID.
        """
        point = Point(x, y)
        for zone_name, info in self.zones.items():
            # If camera_id is provided, only inspect zones on that specific camera view
            if camera_id and info["camera_id"] != camera_id:
                continue
                
            if info["polygon"].contains(point):
                return zone_name
        return None

    def get_zone_type(self, zone_name: str) -> str:
        """Returns the type of zone (e.g. 'entry_exit', 'browsing', 'queue', 'checkout')."""
        if zone_name in self.zones:
            return self.zones[zone_name]["type"]
        return None
