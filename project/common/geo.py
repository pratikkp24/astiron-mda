"""Geospatial utilities for the MDA pipeline."""

import math
from typing import List, Tuple, Dict, Any
import numpy as np


def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    Calculate the great circle distance between two points 
    on the earth (specified in decimal degrees).
    Returns distance in kilometers.
    """
    # Convert decimal degrees to radians
    lat1, lon1, lat2, lon2 = map(math.radians, [lat1, lon1, lat2, lon2])
    
    # Haversine formula
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = math.sin(dlat/2)**2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon/2)**2
    c = 2 * math.asin(math.sqrt(a))
    
    # Radius of earth in kilometers
    r = 6371
    return c * r


def bbox_centroid(bbox: List[float]) -> Tuple[float, float]:
    """
    Calculate centroid of a bounding box.
    bbox format: [min_lon, min_lat, max_lon, max_lat]
    Returns: (lat, lon)
    """
    min_lon, min_lat, max_lon, max_lat = bbox
    centroid_lat = (min_lat + max_lat) / 2
    centroid_lon = (min_lon + max_lon) / 2
    return centroid_lat, centroid_lon


def polygon_centroid(coordinates: List[List[float]]) -> Tuple[float, float]:
    """
    Calculate centroid of a polygon.
    coordinates: list of [lon, lat] pairs
    Returns: (lat, lon)
    """
    if not coordinates:
        return 0.0, 0.0
    
    # For simple rectangular bbox polygons, just average the coordinates
    lons = [coord[0] for coord in coordinates]
    lats = [coord[1] for coord in coordinates]
    
    centroid_lat = sum(lats) / len(lats)
    centroid_lon = sum(lons) / len(lons)
    
    return centroid_lat, centroid_lon


def bbox_to_polygon(bbox: List[float]) -> List[List[float]]:
    """
    Convert bounding box to polygon coordinates.
    bbox format: [min_lon, min_lat, max_lon, max_lat]
    Returns: list of [lon, lat] coordinates forming a closed polygon
    """
    min_lon, min_lat, max_lon, max_lat = bbox
    
    # Create rectangular polygon (closed ring)
    polygon = [
        [min_lon, min_lat],  # bottom-left
        [max_lon, min_lat],  # bottom-right
        [max_lon, max_lat],  # top-right
        [min_lon, max_lat],  # top-left
        [min_lon, min_lat]   # close the ring
    ]
    
    return polygon


def pixel_to_geo(pixel_x: int, pixel_y: int, geotransform: List[float]) -> Tuple[float, float]:
    """
    Convert pixel coordinates to geographic coordinates using geotransform.
    geotransform: [top_left_x, pixel_width, 0, top_left_y, 0, -pixel_height]
    Returns: (lon, lat)
    """
    geo_x = geotransform[0] + pixel_x * geotransform[1] + pixel_y * geotransform[2]
    geo_y = geotransform[3] + pixel_x * geotransform[4] + pixel_y * geotransform[5]
    
    return geo_x, geo_y


def geo_to_pixel(lon: float, lat: float, geotransform: List[float]) -> Tuple[int, int]:
    """
    Convert geographic coordinates to pixel coordinates using geotransform.
    geotransform: [top_left_x, pixel_width, 0, top_left_y, 0, -pixel_height]
    Returns: (pixel_x, pixel_y)
    """
    # Inverse geotransform
    det = geotransform[1] * geotransform[5] - geotransform[2] * geotransform[4]
    
    if det == 0:
        return 0, 0
    
    inv_gt = [
        geotransform[5] / det,
        -geotransform[2] / det,
        -geotransform[4] / det,
        geotransform[1] / det,
        (geotransform[2] * geotransform[3] - geotransform[0] * geotransform[5]) / det,
        (geotransform[0] * geotransform[4] - geotransform[1] * geotransform[3]) / det
    ]
    
    pixel_x = int(inv_gt[0] * lon + inv_gt[1] * lat + inv_gt[4])
    pixel_y = int(inv_gt[2] * lon + inv_gt[3] * lat + inv_gt[5])
    
    return pixel_x, pixel_y


def interpolate_track_midpoints(positions: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Simple track interpolation using midpoints between consecutive positions.
    positions: list of dicts with 'timestamp', 'latitude', 'longitude', 'mmsi'
    Returns: list of interpolated points
    """
    if len(positions) < 2:
        return positions
    
    # Sort by timestamp
    sorted_positions = sorted(positions, key=lambda x: x['timestamp'])
    interpolated = []
    
    for i in range(len(sorted_positions) - 1):
        current = sorted_positions[i]
        next_pos = sorted_positions[i + 1]
        
        # Add current position
        interpolated.append({
            'timestamp': current['timestamp'],
            'path_id': current['mmsi'],
            'point_id': len(interpolated),
            'point_latitude': current['latitude'],
            'Point_longitude': current['longitude'],
            'Speed on Ground': current.get('speed', 0.0),
            'Course on Ground': current.get('heading', 0.0)
        })
        
        # Add midpoint
        mid_lat = (current['latitude'] + next_pos['latitude']) / 2
        mid_lon = (current['longitude'] + next_pos['longitude']) / 2
        
        # Estimate midpoint timestamp (simple average)
        try:
            from datetime import datetime
            current_dt = datetime.fromisoformat(current['timestamp'].replace('Z', '+00:00'))
            next_dt = datetime.fromisoformat(next_pos['timestamp'].replace('Z', '+00:00'))
            mid_dt = current_dt + (next_dt - current_dt) / 2
            mid_timestamp = mid_dt.isoformat() + 'Z'
        except:
            mid_timestamp = current['timestamp']
        
        interpolated.append({
            'timestamp': mid_timestamp,
            'path_id': current['mmsi'],
            'point_id': len(interpolated),
            'point_latitude': mid_lat,
            'Point_longitude': mid_lon,
            'Speed on Ground': current.get('speed', 0.0),
            'Course on Ground': current.get('heading', 0.0)
        })
    
    # Add final position
    final = sorted_positions[-1]
    interpolated.append({
        'timestamp': final['timestamp'],
        'path_id': final['mmsi'],
        'point_id': len(interpolated),
        'point_latitude': final['latitude'],
        'Point_longitude': final['longitude'],
        'Speed on Ground': final.get('speed', 0.0),
        'Course on Ground': final.get('heading', 0.0)
    })
    
    return interpolated


def check_bbox_overlap(bbox1: List[float], bbox2: List[float]) -> bool:
    """
    Check if two bounding boxes overlap.
    bbox format: [min_lon, min_lat, max_lon, max_lat]
    """
    min_lon1, min_lat1, max_lon1, max_lat1 = bbox1
    min_lon2, min_lat2, max_lon2, max_lat2 = bbox2
    
    # Check if boxes don't overlap
    if (max_lon1 < min_lon2 or max_lon2 < min_lon1 or 
        max_lat1 < min_lat2 or max_lat2 < min_lat1):
        return False
    
    return True


def remove_overlapping_bboxes(detections: List[Dict[str, Any]], 
                             overlap_threshold: float = 0.5) -> List[Dict[str, Any]]:
    """
    Remove overlapping bounding boxes, keeping the one with higher score.
    """
    if not detections:
        return detections
    
    # Sort by score (descending)
    sorted_detections = sorted(detections, key=lambda x: x.get('score', 0), reverse=True)
    filtered = []
    
    for detection in sorted_detections:
        bbox = detection.get('bbox', [])
        if len(bbox) != 4:
            continue
            
        # Check if this detection overlaps with any already accepted detection
        overlaps = False
        for accepted in filtered:
            accepted_bbox = accepted.get('bbox', [])
            if len(accepted_bbox) == 4 and check_bbox_overlap(bbox, accepted_bbox):
                overlaps = True
                break
        
        if not overlaps:
            filtered.append(detection)
    
    return filtered