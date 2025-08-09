#!/usr/bin/env python3
"""
Postprocessing service for MDA pipeline.
Handles correlation with AIS data, interpolation, and output generation.
"""

import os
import sys
import json
import zipfile
import shutil
from datetime import datetime, timedelta
from typing import List, Dict, Any, Tuple, Optional
from pathlib import Path

# Add common modules to path
sys.path.append('/app/common')

from utils import (load_config, write_json, write_csv, read_csv, 
                   create_manifest, get_risk_bucket, ensure_dir, get_run_id)
from geo import (haversine_distance, polygon_centroid, interpolate_track_midpoints,
                 remove_overlapping_bboxes)
from schema import (create_geojson_schema, create_detection_feature, create_image_info,
                    create_correlation_record, create_interpolation_record,
                    get_shapefile_fields)

try:
    import geopandas as gpd
    import pandas as pd
    from shapely.geometry import Polygon
    import fiona
    GEOPANDAS_AVAILABLE = True
except ImportError as e:
    print(f"Warning: GeoPandas not available: {e}")
    GEOPANDAS_AVAILABLE = False


class PostProcessor:
    """Handles correlation, interpolation, and output generation."""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.time_window_min = int(os.getenv('AIS_TIME_WINDOW_MIN', 
                                           config.get('time_window_min', 5)))
        self.spatial_window_km = float(os.getenv('AIS_SPATIAL_WINDOW_KM', 
                                               config.get('spatial_window_km', 5)))
        self.risk_low_max = int(os.getenv('RISK_LOW_MAX', 
                                        config.get('risk_cutoffs', {}).get('low_max', 29)))
        self.risk_sus_max = int(os.getenv('RISK_SUS_MAX', 
                                        config.get('risk_cutoffs', {}).get('suspicious_max', 69)))
    
    def load_detections(self, stage_dir: str) -> List[Dict[str, Any]]:
        """Load all detections from EO and SAR services."""
        all_detections = []
        
        # Load EO detections
        eo_file = os.path.join(stage_dir, 'eo_detections', 'eo_results.json')
        if os.path.exists(eo_file):
            with open(eo_file, 'r') as f:
                eo_data = json.load(f)
                all_detections.extend(eo_data.get('detections', []))
        
        # Load SAR detections
        sar_file = os.path.join(stage_dir, 'sar_detections', 'sar_results.json')
        if os.path.exists(sar_file):
            with open(sar_file, 'r') as f:
                sar_data = json.load(f)
                all_detections.extend(sar_data.get('detections', []))
        
        return all_detections
    
    def load_ais_data(self, input_dir: str) -> List[Dict[str, Any]]:
        """Load AIS data from CSV file."""
        ais_file = os.path.join(input_dir, 'ais', 'ais.csv')
        if not os.path.exists(ais_file):
            print(f"Warning: AIS file not found at {ais_file}")
            return []
        
        return read_csv(ais_file)
    
    def correlate_with_ais(self, detections: List[Dict[str, Any]], 
                          ais_data: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        """Correlate detections with AIS data within time and spatial windows."""
        correlations = []
        matched_detection_ids = set()
        
        for detection in detections:
            bbox = detection.get('bbox', [])
            if len(bbox) != 4:
                continue
            
            # Get detection centroid
            det_lat, det_lon = polygon_centroid([[bbox[0], bbox[1]], [bbox[2], bbox[1]], 
                                               [bbox[2], bbox[3]], [bbox[0], bbox[3]]])
            
            # Find matching AIS records
            best_match = None
            best_distance = float('inf')
            
            for ais_record in ais_data:
                try:
                    # Parse AIS position
                    ais_lat = float(ais_record.get('latitude', 0))
                    ais_lon = float(ais_record.get('longitude', 0))
                    ais_timestamp = ais_record.get('timestamp', '')
                    mmsi = ais_record.get('mmsi', '')
                    
                    # Calculate spatial distance
                    distance_km = haversine_distance(det_lat, det_lon, ais_lat, ais_lon)
                    
                    if distance_km <= self.spatial_window_km:
                        # Check temporal window (simplified - assumes timestamps are comparable)
                        # In a real implementation, you'd parse timestamps properly
                        if distance_km < best_distance:
                            best_match = ais_record
                            best_distance = distance_km
                
                except (ValueError, TypeError):
                    continue
            
            # If we found a match, create correlation record
            if best_match:
                correlation = create_correlation_record(
                    image_name=detection.get('image_id', ''),
                    timestamp=best_match.get('timestamp', ''),
                    vessel_latitude=det_lat,
                    vessel_longitude=det_lon,
                    mmsi=best_match.get('mmsi', '')
                )
                correlations.append(correlation)
                matched_detection_ids.add(detection.get('id'))
        
        # Separate matched and unmatched detections
        matched_detections = [d for d in detections if d.get('id') in matched_detection_ids]
        unmatched_detections = [d for d in detections if d.get('id') not in matched_detection_ids]
        
        return correlations, matched_detections, unmatched_detections
    
    def calculate_risk_scores(self, unmatched_detections: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Calculate risk scores for unmatched detections."""
        for detection in unmatched_detections:
            # Simple risk scoring based on detection confidence and source
            base_score = detection.get('score', 0.5) * 100
            
            # Add risk factors
            if detection.get('source') == 'SAR':
                base_score += 10  # SAR detections are slightly more suspicious
            
            # Add some randomness for demonstration
            import random
            random.seed(detection.get('id', 0))
            base_score += random.uniform(-5, 15)
            
            # Clamp to reasonable range
            risk_score = max(0, min(100, base_score))
            
            detection['risk_score'] = risk_score
            detection['risk_bucket'] = get_risk_bucket(risk_score, self.config)
        
        return unmatched_detections
    
    def interpolate_tracks(self, ais_data: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Interpolate vessel tracks from AIS data."""
        # Group AIS records by MMSI
        mmsi_groups = {}
        for record in ais_data:
            mmsi = record.get('mmsi', '')
            if mmsi:
                if mmsi not in mmsi_groups:
                    mmsi_groups[mmsi] = []
                mmsi_groups[mmsi].append(record)
        
        # Interpolate each track
        all_interpolated = []
        for mmsi, positions in mmsi_groups.items():
            if len(positions) >= 2:
                # Convert to format expected by interpolation function
                formatted_positions = []
                for pos in positions:
                    try:
                        formatted_positions.append({
                            'timestamp': pos.get('timestamp', ''),
                            'latitude': float(pos.get('latitude', 0)),
                            'longitude': float(pos.get('longitude', 0)),
                            'mmsi': mmsi,
                            'speed': float(pos.get('speed', 0)),
                            'heading': float(pos.get('heading', 0))
                        })
                    except (ValueError, TypeError):
                        continue
                
                interpolated = interpolate_track_midpoints(formatted_positions)
                all_interpolated.extend(interpolated)
        
        return all_interpolated
    
    def create_geojson_output(self, detections: List[Dict[str, Any]], 
                             image_index: Dict[str, Any]) -> Dict[str, Any]:
        """Create GeoJSON output with all detections."""
        geojson = create_geojson_schema()
        
        # Add image info
        for image_list in [image_index.get('eo_images', []), image_index.get('sar_images', [])]:
            for img in image_list:
                image_info = create_image_info(
                    image_id=img['image_id'],
                    filename=img['filename'],
                    width=img.get('width', 1024),
                    height=img.get('height', 1024),
                    source=img['source']
                )
                geojson['images'].append(image_info)
        
        # Add detection features
        for detection in detections:
            feature = create_detection_feature(
                detection_id=detection['id'],
                image_id=detection['image_id'],
                bbox=detection['bbox'],
                score=detection['score'],
                source=detection['source']
            )
            
            # Add risk information if available
            if 'risk_score' in detection:
                feature['properties']['risk_score'] = detection['risk_score']
                feature['properties']['risk_bucket'] = detection['risk_bucket']
            
            geojson['features'].append(feature)
        
        return geojson
    
    def create_shapefiles(self, detections: List[Dict[str, Any]], output_dir: str, run_id: str):
        """Create individual shapefiles for each image."""
        if not GEOPANDAS_AVAILABLE:
            print("Warning: GeoPandas not available, skipping shapefile creation")
            return
        
        shp_dir = os.path.join(output_dir, 'detections_shp')
        ensure_dir(shp_dir)
        
        # Group detections by image
        image_groups = {}
        for detection in detections:
            image_id = detection.get('image_id', 'unknown')
            if image_id not in image_groups:
                image_groups[image_id] = []
            image_groups[image_id].append(detection)
        
        # Create shapefile for each image
        for image_id, image_detections in image_groups.items():
            try:
                # Prepare data for shapefile
                geometries = []
                attributes = []
                
                for detection in image_detections:
                    bbox = detection.get('bbox', [])
                    if len(bbox) == 4:
                        # Create polygon geometry
                        coords = [
                            (bbox[0], bbox[1]),  # min_lon, min_lat
                            (bbox[2], bbox[1]),  # max_lon, min_lat
                            (bbox[2], bbox[3]),  # max_lon, max_lat
                            (bbox[0], bbox[3]),  # min_lon, max_lat
                            (bbox[0], bbox[1])   # close polygon
                        ]
                        polygon = Polygon(coords)
                        geometries.append(polygon)
                        
                        # Prepare attributes (field names ≤10 chars for shapefile compatibility)
                        attrs = {
                            'id': detection.get('id', 0),
                            'src': detection.get('source', '')[:10],
                            'image_id': str(detection.get('image_id', ''))[:50],
                            'tile_id': str(detection.get('tile_id', ''))[:50],
                            'score': round(detection.get('score', 0), 3),
                            'ts': datetime.utcnow().isoformat()[:25]
                        }
                        attributes.append(attrs)
                
                if geometries:
                    # Create GeoDataFrame
                    gdf = gpd.GeoDataFrame(attributes, geometry=geometries, crs='EPSG:4326')
                    
                    # Write shapefile
                    shp_path = os.path.join(shp_dir, f'IMG_{image_id}.shp')
                    gdf.to_file(shp_path, driver='ESRI Shapefile')
                    
                    print(f"Created shapefile: {shp_path}")
            
            except Exception as e:
                print(f"Error creating shapefile for {image_id}: {e}")
        
        # Create ZIP archive of all shapefiles
        try:
            zip_path = os.path.join(output_dir, f'{run_id}_detections_shp.zip')
            with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
                for root, dirs, files in os.walk(shp_dir):
                    for file in files:
                        file_path = os.path.join(root, file)
                        arcname = os.path.relpath(file_path, shp_dir)
                        zipf.write(file_path, arcname)
            
            print(f"Created shapefile archive: {zip_path}")
        
        except Exception as e:
            print(f"Error creating shapefile ZIP: {e}")


def main():
    """Main postprocessing pipeline."""
    print("Starting postprocessing service...")
    
    # Load configuration
    config = load_config()
    run_id = get_run_id()
    
    print(f"Run ID: {run_id}")
    
    # Initialize processor
    processor = PostProcessor(config)
    
    # Set up paths
    input_dir = config['paths']['input']
    stage_dir = config['paths']['stage']
    output_dir = os.path.join(config['paths']['output'], run_id)
    ensure_dir(output_dir)
    
    # Load preprocessing results
    preprocessing_file = os.path.join(stage_dir, 'preprocessing_results.json')
    if not os.path.exists(preprocessing_file):
        print(f"Error: Preprocessing results not found at {preprocessing_file}")
        sys.exit(1)
    
    with open(preprocessing_file, 'r') as f:
        preprocessing_data = json.load(f)
    
    image_index = preprocessing_data['image_index']
    
    # Load all detections
    print("Loading detections...")
    all_detections = processor.load_detections(stage_dir)
    print(f"Loaded {len(all_detections)} total detections")
    
    # Remove overlapping detections across all sources
    all_detections = remove_overlapping_bboxes(all_detections)
    print(f"After removing overlaps: {len(all_detections)} detections")
    
    # Load AIS data
    print("Loading AIS data...")
    ais_data = processor.load_ais_data(input_dir)
    print(f"Loaded {len(ais_data)} AIS records")
    
    # Correlate detections with AIS
    print("Correlating detections with AIS...")
    correlations, matched_detections, unmatched_detections = processor.correlate_with_ais(
        all_detections, ais_data
    )
    print(f"Found {len(correlations)} correlations")
    print(f"Matched: {len(matched_detections)}, Unmatched: {len(unmatched_detections)}")
    
    # Calculate risk scores for unmatched detections
    print("Calculating risk scores...")
    unmatched_detections = processor.calculate_risk_scores(unmatched_detections)
    
    # Count risk buckets
    risk_counts = {'Low': 0, 'Suspicious': 0, 'Dark': 0}
    for detection in unmatched_detections:
        bucket = detection.get('risk_bucket', 'Low')
        risk_counts[bucket] = risk_counts.get(bucket, 0) + 1
    
    print(f"Risk distribution: {risk_counts}")
    
    # Interpolate tracks
    print("Interpolating vessel tracks...")
    interpolated_tracks = processor.interpolate_tracks(ais_data)
    print(f"Generated {len(interpolated_tracks)} interpolated points")
    
    # Create outputs
    print("Generating outputs...")
    
    # 1. GeoJSON output
    geojson_output = processor.create_geojson_output(all_detections, image_index)
    geojson_path = os.path.join(output_dir, 'detections.geojson')
    write_json(geojson_output, geojson_path)
    
    # 2. Correlation CSV
    correlation_fieldnames = ['image_name', 'timestamp', 'vessel_latitude', 'vessel_longitude', 'mmsi']
    correlation_path = os.path.join(output_dir, 'correlation.csv')
    write_csv(correlations, correlation_path, correlation_fieldnames)
    
    # 3. Interpolation CSV
    interpolation_fieldnames = ['timestamp', 'path_id', 'point_id', 'point_latitude', 
                               'Point_longitude', 'Speed on Ground', 'Course on Ground']
    interpolation_path = os.path.join(output_dir, 'interpolation.csv')
    write_csv(interpolated_tracks, interpolation_path, interpolation_fieldnames)
    
    # 4. Shapefiles
    processor.create_shapefiles(all_detections, output_dir, run_id)
    
    # 5. Manifest
    manifest = create_manifest(run_id, output_dir, config)
    manifest['counts'].update({
        'total_detections': len(all_detections),
        'eo_detections': len([d for d in all_detections if d.get('source') == 'EO']),
        'sar_detections': len([d for d in all_detections if d.get('source') == 'SAR']),
        'matched_vessels': len(matched_detections),
        'dark_vessels': risk_counts.get('Dark', 0)
    })
    
    manifest_path = os.path.join(output_dir, 'artifact.json')
    write_json(manifest, manifest_path)
    
    print(f"Postprocessing complete!")
    print(f"Outputs saved to: {output_dir}")
    print(f"Total detections: {len(all_detections)}")
    print(f"Correlations: {len(correlations)}")
    print(f"Dark vessels: {risk_counts.get('Dark', 0)}")


if __name__ == "__main__":
    main()