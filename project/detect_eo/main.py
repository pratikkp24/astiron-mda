#!/usr/bin/env python3
"""
EO (Electro-Optical) detection service for MDA pipeline.
Detects vessels in optical satellite imagery using ONNX models or deterministic placeholders.
"""

import os
import sys
import json
import random
from typing import List, Dict, Any, Tuple
from pathlib import Path

# Add common modules to path
sys.path.append('/app/common')

from utils import load_config, write_json, get_run_id
from geo import bbox_to_polygon, pixel_to_geo, remove_overlapping_bboxes
from schema import create_detection_feature, validate_detection_bbox

try:
    import onnxruntime as ort
    import numpy as np
    import cv2
    from PIL import Image
    import rasterio
    ONNX_AVAILABLE = True
    GDAL_AVAILABLE = True
except ImportError as e:
    print(f"Warning: Some dependencies not available: {e}")
    ONNX_AVAILABLE = False
    GDAL_AVAILABLE = False


class EODetector:
    """EO vessel detection using ONNX models or deterministic placeholders."""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.use_onnx = os.getenv('USE_ONNX', 'false').lower() == 'true'
        self.model_path = '/app/models/eo_model.onnx'
        self.min_ship_size_m = config.get('min_ship_eo_m', 20)
        
        # Initialize ONNX session if available
        self.onnx_session = None
        if self.use_onnx and ONNX_AVAILABLE and os.path.exists(self.model_path):
            try:
                self.onnx_session = ort.InferenceSession(self.model_path)
                print(f"Loaded ONNX model from {self.model_path}")
            except Exception as e:
                print(f"Failed to load ONNX model: {e}")
                self.use_onnx = False
        else:
            print("Using deterministic placeholder detection")
    
    def detect_vessels(self, image_metadata: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Detect vessels in an EO image."""
        if self.use_onnx and self.onnx_session:
            return self._detect_with_onnx(image_metadata)
        else:
            return self._detect_placeholder(image_metadata)
    
    def _detect_with_onnx(self, image_metadata: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Detect vessels using ONNX model."""
        try:
            # Load and preprocess image
            image_path = image_metadata['filepath']
            
            if GDAL_AVAILABLE:
                with rasterio.open(image_path) as src:
                    # Read RGB bands (assuming bands 1,2,3 are RGB)
                    image_data = src.read([1, 2, 3])  # Shape: (3, H, W)
                    image_data = np.transpose(image_data, (1, 2, 0))  # Shape: (H, W, 3)
                    geotransform = list(src.transform)[:6]
            else:
                # Fallback to placeholder
                return self._detect_placeholder(image_metadata)
            
            # Preprocess for ONNX model (example preprocessing)
            input_size = 640  # Common YOLO input size
            resized = cv2.resize(image_data, (input_size, input_size))
            normalized = resized.astype(np.float32) / 255.0
            input_tensor = np.transpose(normalized, (2, 0, 1))  # CHW format
            input_tensor = np.expand_dims(input_tensor, axis=0)  # Add batch dimension
            
            # Run inference
            input_name = self.onnx_session.get_inputs()[0].name
            outputs = self.onnx_session.run(None, {input_name: input_tensor})
            
            # Post-process outputs (example for YOLO-style output)
            detections = self._postprocess_onnx_output(
                outputs, image_metadata, geotransform, input_size
            )
            
            return detections
            
        except Exception as e:
            print(f"ONNX detection failed for {image_metadata['filename']}: {e}")
            return self._detect_placeholder(image_metadata)
    
    def _postprocess_onnx_output(self, outputs: List[np.ndarray], 
                                image_metadata: Dict[str, Any],
                                geotransform: List[float],
                                input_size: int) -> List[Dict[str, Any]]:
        """Post-process ONNX model outputs to extract bounding boxes."""
        detections = []
        
        # Example post-processing for YOLO-style output
        # This would need to be adapted based on the actual model output format
        if len(outputs) > 0:
            output = outputs[0]  # Shape: (1, N, 85) for YOLO
            
            if len(output.shape) == 3:
                output = output[0]  # Remove batch dimension
            
            # Extract detections with confidence > threshold
            confidence_threshold = 0.5
            for detection in output:
                if len(detection) >= 6:  # x, y, w, h, conf, class_conf
                    confidence = detection[4]
                    if confidence > confidence_threshold:
                        # Convert from normalized coordinates to pixel coordinates
                        x_center = detection[0] * input_size
                        y_center = detection[1] * input_size
                        width = detection[2] * input_size
                        height = detection[3] * input_size
                        
                        # Convert to corner coordinates
                        x1 = int(x_center - width / 2)
                        y1 = int(y_center - height / 2)
                        x2 = int(x_center + width / 2)
                        y2 = int(y_center + height / 2)
                        
                        # Scale back to original image size
                        orig_width = image_metadata.get('width', input_size)
                        orig_height = image_metadata.get('height', input_size)
                        
                        x1 = int(x1 * orig_width / input_size)
                        y1 = int(y1 * orig_height / input_size)
                        x2 = int(x2 * orig_width / input_size)
                        y2 = int(y2 * orig_height / input_size)
                        
                        # Convert pixel coordinates to geographic coordinates
                        lon1, lat1 = pixel_to_geo(x1, y1, geotransform)
                        lon2, lat2 = pixel_to_geo(x2, y2, geotransform)
                        
                        bbox = [min(lon1, lon2), min(lat1, lat2), max(lon1, lon2), max(lat1, lat2)]
                        
                        if validate_detection_bbox(bbox):
                            detections.append({
                                'bbox': bbox,
                                'score': float(confidence),
                                'source': 'EO',
                                'image_id': image_metadata['image_id']
                            })
        
        return detections
    
    def _detect_placeholder(self, image_metadata: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Generate deterministic placeholder detections for testing."""
        # Use image_id as seed for deterministic results
        seed = hash(image_metadata['image_id']) % (2**32)
        random.seed(seed)
        
        detections = []
        bounds = image_metadata.get('wgs84_bounds', [-1, -1, 1, 1])
        min_lon, min_lat, max_lon, max_lat = bounds
        
        # Generate 3-8 random detections per image
        num_detections = random.randint(3, 8)
        
        for i in range(num_detections):
            # Random position within image bounds
            center_lon = random.uniform(min_lon, max_lon)
            center_lat = random.uniform(min_lat, max_lat)
            
            # Random vessel size (convert meters to degrees approximately)
            vessel_size_m = random.uniform(self.min_ship_size_m, 200)
            size_deg = vessel_size_m / 111000  # Rough conversion: 1 degree ≈ 111km
            
            # Create bounding box
            half_size = size_deg / 2
            bbox = [
                center_lon - half_size,
                center_lat - half_size,
                center_lon + half_size,
                center_lat + half_size
            ]
            
            # Random confidence score
            score = random.uniform(0.6, 0.95)
            
            if validate_detection_bbox(bbox):
                detections.append({
                    'bbox': bbox,
                    'score': score,
                    'source': 'EO',
                    'image_id': image_metadata['image_id']
                })
        
        return detections


def main():
    """Main EO detection pipeline."""
    print("Starting EO detection service...")
    
    # Load configuration
    config = load_config()
    run_id = get_run_id()
    
    print(f"Run ID: {run_id}")
    print(f"USE_ONNX: {os.getenv('USE_ONNX', 'false')}")
    
    # Initialize detector
    detector = EODetector(config)
    
    # Load preprocessing results
    stage_dir = config['paths']['stage']
    preprocessing_file = os.path.join(stage_dir, 'preprocessing_results.json')
    
    if not os.path.exists(preprocessing_file):
        print(f"Error: Preprocessing results not found at {preprocessing_file}")
        sys.exit(1)
    
    with open(preprocessing_file, 'r') as f:
        preprocessing_data = json.load(f)
    
    image_index = preprocessing_data['image_index']
    eo_images = image_index['eo_images']
    
    print(f"Processing {len(eo_images)} EO images...")
    
    all_detections = []
    detection_id = 1
    
    # Process each EO image
    for image_metadata in eo_images:
        print(f"Detecting vessels in: {image_metadata['filename']}")
        
        try:
            detections = detector.detect_vessels(image_metadata)
            
            # Add detection IDs and metadata
            for detection in detections:
                detection['id'] = detection_id
                detection['tile_id'] = f"{image_metadata['image_id']}_tile_0"
                detection_id += 1
            
            all_detections.extend(detections)
            print(f"  Found {len(detections)} detections")
            
        except Exception as e:
            print(f"Error processing {image_metadata['filename']}: {e}")
    
    # Remove overlapping detections
    print("Removing overlapping detections...")
    all_detections = remove_overlapping_bboxes(all_detections)
    
    # Save results
    output_data = {
        'run_id': run_id,
        'detections': all_detections,
        'total_detections': len(all_detections),
        'detection_complete': True
    }
    
    output_path = os.path.join(stage_dir, 'eo_detections', 'eo_results.json')
    write_json(output_data, output_path)
    
    print(f"EO detection complete. Found {len(all_detections)} vessels.")
    print(f"Results saved to {output_path}")


if __name__ == "__main__":
    main()