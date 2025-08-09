"""Schema definitions for MDA pipeline outputs."""

from typing import Dict, List, Any
from datetime import datetime


def create_geojson_schema() -> Dict[str, Any]:
    """Create base GeoJSON schema structure."""
    return {
        "type": "FeatureCollection",
        "info": {
            "description": "Maritime vessel detections from EO and SAR imagery",
            "version": "1.0",
            "year": datetime.now().year,
            "contributor": "Astiron MDA Pipeline",
            "date_created": datetime.utcnow().isoformat() + "Z"
        },
        "images": [],
        "categories": [
            {
                "id": 1,
                "name": "vessel",
                "supercategory": "maritime"
            }
        ],
        "features": []
    }


def create_detection_feature(detection_id: int, 
                           image_id: str,
                           bbox: List[float],
                           score: float,
                           source: str,
                           timestamp: str = None) -> Dict[str, Any]:
    """
    Create a GeoJSON feature for a detection.
    bbox format: [min_lon, min_lat, max_lon, max_lat]
    """
    from .geo import bbox_to_polygon
    
    polygon_coords = bbox_to_polygon(bbox)
    
    feature = {
        "type": "Feature",
        "id": detection_id,
        "geometry": {
            "type": "Polygon",
            "coordinates": [polygon_coords]
        },
        "properties": {
            "id": detection_id,
            "image_id": image_id,
            "category_id": 1,
            "score": round(score, 3),
            "source": source,  # "EO" or "SAR"
            "bbox": bbox,
            "area": (bbox[2] - bbox[0]) * (bbox[3] - bbox[1])
        }
    }
    
    if timestamp:
        feature["properties"]["timestamp"] = timestamp
    
    return feature


def create_image_info(image_id: str, 
                     filename: str,
                     width: int,
                     height: int,
                     source: str) -> Dict[str, Any]:
    """Create image info entry for GeoJSON."""
    return {
        "id": image_id,
        "file_name": filename,
        "width": width,
        "height": height,
        "source": source,
        "date_captured": datetime.utcnow().isoformat() + "Z"
    }


def create_correlation_record(image_name: str,
                            timestamp: str,
                            vessel_latitude: float,
                            vessel_longitude: float,
                            mmsi: str) -> Dict[str, Any]:
    """Create correlation CSV record."""
    return {
        "image_name": image_name,
        "timestamp": timestamp,
        "vessel_latitude": vessel_latitude,
        "vessel_longitude": vessel_longitude,
        "mmsi": mmsi
    }


def create_interpolation_record(timestamp: str,
                              path_id: str,
                              point_id: int,
                              point_latitude: float,
                              point_longitude: float,
                              speed_on_ground: float,
                              course_on_ground: float) -> Dict[str, Any]:
    """Create interpolation CSV record."""
    return {
        "timestamp": timestamp,
        "path_id": path_id,
        "point_id": point_id,
        "point_latitude": point_latitude,
        "Point_longitude": point_longitude,
        "Speed on Ground": speed_on_ground,
        "Course on Ground": course_on_ground
    }


def validate_detection_bbox(bbox: List[float]) -> bool:
    """Validate that bbox is properly formatted and reasonable."""
    if len(bbox) != 4:
        return False
    
    min_lon, min_lat, max_lon, max_lat = bbox
    
    # Check that min < max
    if min_lon >= max_lon or min_lat >= max_lat:
        return False
    
    # Check reasonable lat/lon ranges
    if not (-90 <= min_lat <= 90 and -90 <= max_lat <= 90):
        return False
    
    if not (-180 <= min_lon <= 180 and -180 <= max_lon <= 180):
        return False
    
    return True


def get_shapefile_fields() -> List[Dict[str, Any]]:
    """Get field definitions for shapefile output."""
    return [
        {"name": "id", "type": "int", "width": 10},
        {"name": "src", "type": "str", "width": 10},  # "EO" or "SAR"
        {"name": "image_id", "type": "str", "width": 50},
        {"name": "tile_id", "type": "str", "width": 50},
        {"name": "score", "type": "float", "width": 10, "precision": 3},
        {"name": "ts", "type": "str", "width": 25}  # timestamp
    ]