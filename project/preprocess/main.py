#!/usr/bin/env python3
"""
Preprocessing service for MDA pipeline.
Handles image indexing, CRS validation, and prepares data for detection services.
"""

import os
import sys
import json
import glob
from pathlib import Path
from typing import List, Dict, Any, Optional

# Add common modules to path
sys.path.append('/app/common')

from utils import load_config, write_json, ensure_dir, get_run_id
from geo import pixel_to_geo, geo_to_pixel

try:
    import rasterio
    from rasterio.crs import CRS
    from rasterio.warp import transform_bounds
    GDAL_AVAILABLE = True
except ImportError:
    print("Warning: GDAL/rasterio not available, using stub mode")
    GDAL_AVAILABLE = False


class ImageProcessor:
    """Handles image preprocessing and indexing."""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.input_dir = config['paths']['input']
        self.stage_dir = config['paths']['stage']
        
    def index_images(self) -> Dict[str, List[Dict[str, Any]]]:
        """Index all available images and extract metadata."""
        index = {
            'eo_images': [],
            'sar_images': []
        }
        
        # Index EO images
        eo_dir = os.path.join(self.input_dir, 'eo')
        if os.path.exists(eo_dir):
            eo_files = glob.glob(os.path.join(eo_dir, '*.jp2')) + \
                      glob.glob(os.path.join(eo_dir, '*.tif')) + \
                      glob.glob(os.path.join(eo_dir, '*.tiff'))
            
            for filepath in eo_files:
                metadata = self._extract_image_metadata(filepath, 'EO')
                if metadata:
                    index['eo_images'].append(metadata)
        
        # Index SAR images  
        sar_dir = os.path.join(self.input_dir, 'sar')
        if os.path.exists(sar_dir):
            sar_files = glob.glob(os.path.join(sar_dir, '*.tif')) + \
                       glob.glob(os.path.join(sar_dir, '*.tiff'))
            
            for filepath in sar_files:
                metadata = self._extract_image_metadata(filepath, 'SAR')
                if metadata:
                    index['sar_images'].append(metadata)
        
        return index
    
    def _extract_image_metadata(self, filepath: str, source: str) -> Optional[Dict[str, Any]]:
        """Extract metadata from an image file."""
        try:
            filename = os.path.basename(filepath)
            image_id = os.path.splitext(filename)[0]
            
            metadata = {
                'image_id': image_id,
                'filename': filename,
                'filepath': filepath,
                'source': source,
                'file_size': os.path.getsize(filepath)
            }
            
            if GDAL_AVAILABLE:
                with rasterio.open(filepath) as src:
                    metadata.update({
                        'width': src.width,
                        'height': src.height,
                        'crs': str(src.crs) if src.crs else 'UNKNOWN',
                        'bounds': list(src.bounds),
                        'transform': list(src.transform)[:6],
                        'dtype': str(src.dtypes[0]),
                        'band_count': src.count
                    })
                    
                    # Convert bounds to WGS84 if needed
                    if src.crs and src.crs != CRS.from_epsg(4326):
                        wgs84_bounds = transform_bounds(src.crs, CRS.from_epsg(4326), *src.bounds)
                        metadata['wgs84_bounds'] = list(wgs84_bounds)
                    else:
                        metadata['wgs84_bounds'] = list(src.bounds)
            else:
                # Stub metadata when GDAL not available
                metadata.update({
                    'width': 1024,
                    'height': 1024,
                    'crs': 'EPSG:4326',
                    'bounds': [-1.0, -1.0, 1.0, 1.0],
                    'wgs84_bounds': [-1.0, -1.0, 1.0, 1.0],
                    'transform': [1.0, 0.0, 0.0, 1.0, 0.0, 0.0],
                    'dtype': 'uint16',
                    'band_count': 3
                })
            
            return metadata
            
        except Exception as e:
            print(f"Error processing {filepath}: {e}")
            return None
    
    def apply_cloud_mask(self, image_path: str) -> str:
        """Apply cloud masking (stub implementation)."""
        # TODO: Implement cloud masking when models are available
        print(f"Cloud masking stub for {image_path}")
        return image_path
    
    def apply_land_mask(self, image_path: str) -> str:
        """Apply land masking (stub implementation)."""
        # TODO: Implement land masking using Natural Earth coastline data
        print(f"Land masking stub for {image_path}")
        return image_path
    
    def create_tiles(self, image_metadata: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Create tile index for large images (stub implementation)."""
        # TODO: Implement tiling for large images
        tiles = [{
            'tile_id': f"{image_metadata['image_id']}_tile_0",
            'image_id': image_metadata['image_id'],
            'bounds': image_metadata.get('wgs84_bounds', [-1, -1, 1, 1]),
            'pixel_bounds': [0, 0, image_metadata.get('width', 1024), image_metadata.get('height', 1024)]
        }]
        
        return tiles


def main():
    """Main preprocessing pipeline."""
    print("Starting preprocessing service...")
    
    # Load configuration
    config = load_config()
    run_id = get_run_id()
    
    print(f"Run ID: {run_id}")
    print(f"GDAL Available: {GDAL_AVAILABLE}")
    
    # Initialize processor
    processor = ImageProcessor(config)
    
    # Ensure stage directories exist
    stage_dir = config['paths']['stage']
    ensure_dir(os.path.join(stage_dir, 'tiles'))
    ensure_dir(os.path.join(stage_dir, 'eo_detections'))
    ensure_dir(os.path.join(stage_dir, 'sar_detections'))
    
    # Index all images
    print("Indexing images...")
    image_index = processor.index_images()
    
    print(f"Found {len(image_index['eo_images'])} EO images")
    print(f"Found {len(image_index['sar_images'])} SAR images")
    
    # Process each image type
    all_tiles = []
    
    for image_metadata in image_index['eo_images']:
        print(f"Processing EO image: {image_metadata['filename']}")
        
        # Apply preprocessing steps (stubs for now)
        masked_path = processor.apply_cloud_mask(image_metadata['filepath'])
        masked_path = processor.apply_land_mask(masked_path)
        
        # Create tiles
        tiles = processor.create_tiles(image_metadata)
        all_tiles.extend(tiles)
    
    for image_metadata in image_index['sar_images']:
        print(f"Processing SAR image: {image_metadata['filename']}")
        
        # Apply preprocessing steps (stubs for now)
        masked_path = processor.apply_land_mask(image_metadata['filepath'])
        
        # Create tiles
        tiles = processor.create_tiles(image_metadata)
        all_tiles.extend(tiles)
    
    # Save processing results
    output_data = {
        'run_id': run_id,
        'image_index': image_index,
        'tiles': all_tiles,
        'preprocessing_complete': True
    }
    
    output_path = os.path.join(stage_dir, 'preprocessing_results.json')
    write_json(output_data, output_path)
    
    print(f"Preprocessing complete. Results saved to {output_path}")
    print(f"Total tiles created: {len(all_tiles)}")


if __name__ == "__main__":
    main()