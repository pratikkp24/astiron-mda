#!/usr/bin/env python3
"""
SAR (Synthetic Aperture Radar) detection service for MDA pipeline.
Detects vessels in SAR imagery using ONNX models or deterministic placeholders.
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
    from skimage import measure, morphology
    ONNX_AVAILABLE = True
    GDAL_AVAILABLE = True
    SKIMAGE_AVAILABLE = True
except ImportError as e:
    print(f"Warning: Some dependencies not available: {e}")
    ONNX_AVAILABLE = False
    GDAL_AVAILABLE = False
    SKIMAGE_AVAILABLE = False


class SARDetector:
    """SAR vessel detection using ONNX models or deterministic placeholders."""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.use_onnx = os.getenv('USE_ONNX', 'false').lower() == 'true'
        self.model_path = '/app/models/sar_model.onnx'
        self.min_ship_size_m = config.get('min_ship_sar_m', 15)
        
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
        """Detect vessels in a SAR image."""
        if self.use_onnx and self.onnx_session:
            return self._detect_with_onnx(image_metadata)
        else:
            return self._detect_placeholder(image_metadata)
    
    def _detect_with_onnx(self, image_metadata: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Detect vessels using ONNX UNet-style model."""
        try:
            # Load and preprocess SAR image
            image_path = image_metadata['filepath']
            
            if GDAL_AVAILABLE:
                with rasterio.open(image_path) as src:
                    # Read first band (SAR is typically single-band)
                    image_data = src.read(1)  # Shape: (H, W)
                    geotransform = list(src.transform)[:6]
            else:
                # Fallback to placeholder
                return self._detect_placeholder(image_metadata)
            
            # Preprocess for ONNX model
            input_size = 512  # Common UNet input size
            resized = cv2.resize(image_data, (input_size, input_size))
            
            # Normalize SAR data (example preprocessing)
            normalized = (resized - np.mean(resized)) / (np.std(resized) + 1e-8)
            normalized = np.clip(normalized, -3, 3)  # Clip outliers
            normalized = (normalized + 3) / 6  # Scale to [0, 1]
            
            # Add channel and batch dimensions
            input_tensor = normalized.astype(np.float32)
            input_tensor = np.expand_dims(input_tensor, axis=0)  # Add channel dim
            input_tensor = np.expand_dims(input_tensor, axis=0)  # Add batch dim
            
            # Run inference
            input_name = self.onnx_session.get_inputs()[0].name
            outputs = self.onnx_session.run(None, {input_name: input_tensor})
            
            # Post-process UNet output (segmentation mask)
            detections = self._postprocess_unet_output(
                outputs, image_metadata, geotransform, input_size
            )
            
            return detections
            
        except Exception as e:
            print(f"ONNX detection failed for {image_metadata['filename']}: {e}")
            return self._detect_placeholder(image_metadata)
    
    def _postprocess_unet_output(self, outputs: List[np.ndarray], 
                                image_metadata: Dict[str, Any],
                                geotransform: List[float],
                                input_size: int) -> List[Dict[str, Any]]:
        """Post-process UNet segmentation output to extract bounding boxes."""
        detections = []
        
        if len(outputs) > 0 and SKIMAGE_AVAILABLE:
            # Get segmentation mask
            mask = outputs[0]  # Shape: (1, 1, H, W) or (1, H, W)
            
            # Remove batch and channel dimensions
            while len(mask.shape) > 2:
                mask = mask[0]
            
            # Threshold to binary mask
            binary_mask = mask > 0.5
            
            # Remove small objects and fill holes
            binary_mask = morphology.remove_small_objects(binary_mask, min_size=50)
            binary_mask = morphology.remove_small_holes(binary_mask, area_threshold=20)
            
            # Find connected components
            labeled_mask = measure.label(binary_mask)
            regions = measure.regionprops(labeled_mask)
            
            orig_width = image_metadata.get('width', input_size)
            orig_height = image_metadata.get('height', input_size)
            
            for region in regions:
                # Get bounding box in mask coordinates
                min_row, min_col, max_row, max_col = region.bbox
                
                # Scale back to original image size
                min_col = int(min_col * orig_width / input_size)
                min_row = int(min_row * orig_height / input_size)
                max_col = int(max_col * orig_width / input_size)
                max_row = int(max_row * orig_height / input_size)
                
                # Convert pixel coordinates to geographic coordinates
                lon1, lat1 = pixel_to_geo(min_col, min_row, geotransform)
                lon2, lat2 = pixel_to_geo(max_col, max_row, geotransform)
                
                bbox = [min(lon1, lon2), min(lat1, lat2), max(lon1, lon2), max(lat1, lat2)]
                
                # Calculate confidence based on region properties
                confidence = min(0.95, 0.5 + region.area / 1000)
                
                if validate_detection_bbox(bbox):
                    detections.append({
                        'bbox': bbox,
                        'score': float(confidence),
                        'source': 'SAR',
                        'image_id': image_metadata['image_id']
                    })
        
        return detections
    
    def _detect_placeholder(self, image_metadata: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Generate deterministic placeholder detections for testing."""
        # Use image_id as seed for deterministic results
        seed = hash(image_metadata['image_id'] + '_SAR') % (2**32)
        random.seed(seed)
        
        detections = []
        bounds = image_metadata.get('wgs84_bounds', [-1, -1, 1, 1])
        min_lon, min_lat, max_lon, max_lat = bounds
        
        # Generate 2-6 random detections per image (SAR typically has fewer detections)
        num_detections = random.randint(2, 6)
        
        for i in range(num_detections):
            # Random position within image bounds
            center_lon = random.uniform(min_lon, max_lon)
            center_lat = random.uniform(min_lat, max_lat)
            
            # Random vessel size (convert meters to degrees approximately)
            vessel_size_m = random.uniform(self.min_ship_size_m, 150)
            size_deg = vessel_size_m / 111000  # Rough conversion: 1 degree ≈ 111km
            
            # Create bounding box
            half_size = size_deg / 2
            bbox = [
                center_lon - half_size,
                center_lat - half_size,
                center_lon + half_size,
                center_lat + half_size
            ]
            
            # Random confidence score (SAR typically has lower confidence)
            score = random.uniform(0.5, 0.85)
            
            if validate_detection_bbox(bbox):
                detections.append({
                    'bbox': bbox,
                    'score': score,
                    'source': 'SAR',
                    'image_id': image_metadata['image_id']
                })
        
        return detections


def main():
    """Main SAR detection pipeline."""
    print("Starting SAR detection service...")
    
    # Load configuration
    config = load_config()
    run_id = get_run_id()
    
    print(f"Run ID: {run_id}")
    print(f"USE_ONNX: {os.getenv('USE_ONNX', 'false')}")
    
    # Initialize detector
    detector = SARDetector(config)
    
    # Load preprocessing results
    stage_dir = config['paths']['stage']
    preprocessing_file = os.path.join(stage_dir, 'preprocessing_results.json')
    
    if not os.path.exists(preprocessing_file):
        print(f"Error: Preprocessing results not found at {preprocessing_file}")
        sys.exit(1)
    
    with open(preprocessing_file, 'r') as f:
        preprocessing_data = json.load(f)
    
    image_index = preprocessing_data['image_index']
    sar_images = image_index['sar_images']
    
    print(f"Processing {len(sar_images)} SAR images...")
    
    all_detections = []
    detection_id = 1000  # Start SAR IDs at 1000 to avoid conflicts with EO
    
    # Process each SAR image
    for image_metadata in sar_images:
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
    
    output_path = os.path.join(stage_dir, 'sar_detections', 'sar_results.json')
    write_json(output_data, output_path)
    
    print(f"SAR detection complete. Found {len(all_detections)} vessels.")
    print(f"Results saved to {output_path}")


if __name__ == "__main__":
    main()