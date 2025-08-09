#!/usr/bin/env python3
"""
GPKG tools for working with GeoPackage files.
Provides utilities to list layers, export to GeoJSON, and convert point layers to AIS CSV format.
"""

import argparse
import sys
import json
import csv
from pathlib import Path
from typing import List, Dict, Any, Optional

try:
    import fiona
    import geopandas as gpd
    GEOPANDAS_AVAILABLE = True
except ImportError:
    print("Error: GeoPandas and Fiona are required for GPKG tools")
    print("Install with: pip install geopandas fiona")
    GEOPANDAS_AVAILABLE = False
    sys.exit(1)


def list_gpkg_info(gpkg_path: str) -> None:
    """List all layers in a GeoPackage file with their info."""
    try:
        layers = fiona.listlayers(gpkg_path)
        print(f"GeoPackage: {gpkg_path}")
        print(f"Found {len(layers)} layers:")
        print("-" * 50)
        
        for layer_name in layers:
            try:
                with fiona.open(gpkg_path, layer=layer_name) as src:
                    print(f"Layer: {layer_name}")
                    print(f"  Geometry: {src.schema['geometry']}")
                    print(f"  Features: {len(src)}")
                    print(f"  CRS: {src.crs}")
                    print(f"  Bounds: {src.bounds}")
                    
                    # Show field names
                    fields = list(src.schema['properties'].keys())
                    print(f"  Fields: {', '.join(fields[:10])}")
                    if len(fields) > 10:
                        print(f"    ... and {len(fields) - 10} more")
                    print()
                    
            except Exception as e:
                print(f"Layer: {layer_name} (Error reading: {e})")
                print()
                
    except Exception as e:
        print(f"Error reading GeoPackage: {e}")


def export_to_geojson(gpkg_path: str, layer_name: str, output_path: str) -> None:
    """Export a layer from GeoPackage to GeoJSON."""
    try:
        # Read the layer
        gdf = gpd.read_file(gpkg_path, layer=layer_name)
        
        # Convert to WGS84 if needed
        if gdf.crs and gdf.crs.to_epsg() != 4326:
            print(f"Converting from {gdf.crs} to WGS84...")
            gdf = gdf.to_crs('EPSG:4326')
        
        # Export to GeoJSON
        gdf.to_file(output_path, driver='GeoJSON')
        
        print(f"Exported {len(gdf)} features from layer '{layer_name}' to {output_path}")
        
    except Exception as e:
        print(f"Error exporting to GeoJSON: {e}")


def convert_to_ais_csv(gpkg_path: str, layer_name: str, output_path: str, 
                      mmsi_field: Optional[str] = None,
                      timestamp_field: Optional[str] = None,
                      speed_field: Optional[str] = None,
                      heading_field: Optional[str] = None,
                      vessel_type_field: Optional[str] = None) -> None:
    """Convert a point layer to AIS CSV format."""
    try:
        # Read the layer
        gdf = gpd.read_file(gpkg_path, layer=layer_name)
        
        # Check if it's a point layer
        if not all(geom.geom_type == 'Point' for geom in gdf.geometry):
            print("Warning: Layer contains non-point geometries. Only points will be converted.")
            gdf = gdf[gdf.geometry.geom_type == 'Point']
        
        # Convert to WGS84 if needed
        if gdf.crs and gdf.crs.to_epsg() != 4326:
            print(f"Converting from {gdf.crs} to WGS84...")
            gdf = gdf.to_crs('EPSG:4326')
        
        # Extract coordinates
        gdf['longitude'] = gdf.geometry.x
        gdf['latitude'] = gdf.geometry.y
        
        # Map fields or use defaults
        field_mapping = {}
        available_fields = list(gdf.columns)
        
        print(f"Available fields: {', '.join(available_fields)}")
        
        # Auto-detect or use provided field mappings
        def find_field(candidates: List[str], provided: Optional[str] = None) -> Optional[str]:
            if provided and provided in available_fields:
                return provided
            
            for candidate in candidates:
                matches = [f for f in available_fields if candidate.lower() in f.lower()]
                if matches:
                    return matches[0]
            return None
        
        # Map common AIS fields
        mmsi_col = find_field(['mmsi', 'imo', 'vessel_id', 'ship_id'], mmsi_field)
        timestamp_col = find_field(['timestamp', 'time', 'datetime', 'date'], timestamp_field)
        speed_col = find_field(['speed', 'sog', 'velocity'], speed_field)
        heading_col = find_field(['heading', 'course', 'cog', 'direction'], heading_field)
        vessel_type_col = find_field(['type', 'vessel_type', 'ship_type', 'category'], vessel_type_field)
        
        print(f"Field mapping:")
        print(f"  MMSI: {mmsi_col or 'AUTO-GENERATED'}")
        print(f"  Timestamp: {timestamp_col or 'AUTO-GENERATED'}")
        print(f"  Speed: {speed_col or 'DEFAULT (10.0)'}")
        print(f"  Heading: {heading_col or 'DEFAULT (0.0)'}")
        print(f"  Vessel Type: {vessel_type_col or 'DEFAULT (Unknown)'}")
        
        # Prepare AIS records
        ais_records = []
        
        for idx, row in gdf.iterrows():
            record = {
                'mmsi': str(row[mmsi_col]) if mmsi_col else f"99{idx:07d}",  # Generate MMSI if not available
                'timestamp': str(row[timestamp_col]) if timestamp_col else "2024-01-15T10:00:00Z",
                'latitude': round(row['latitude'], 6),
                'longitude': round(row['longitude'], 6),
                'speed': float(row[speed_col]) if speed_col else 10.0,
                'heading': float(row[heading_col]) if heading_col else 0.0,
                'vessel_type': str(row[vessel_type_col]) if vessel_type_col else "Unknown"
            }
            ais_records.append(record)
        
        # Write to CSV
        fieldnames = ['mmsi', 'timestamp', 'latitude', 'longitude', 'speed', 'heading', 'vessel_type']
        
        with open(output_path, 'w', newline='') as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(ais_records)
        
        print(f"Converted {len(ais_records)} points to AIS CSV: {output_path}")
        
    except Exception as e:
        print(f"Error converting to AIS CSV: {e}")


def main():
    """Main CLI interface."""
    parser = argparse.ArgumentParser(description="GPKG Tools for MDA Pipeline")
    subparsers = parser.add_subparsers(dest='command', help='Available commands')
    
    # Info command
    info_parser = subparsers.add_parser('info', help='List layers and info from GPKG')
    info_parser.add_argument('gpkg', help='Path to GeoPackage file')
    
    # Export GeoJSON command
    export_parser = subparsers.add_parser('export-geojson', help='Export layer to GeoJSON')
    export_parser.add_argument('gpkg', help='Path to GeoPackage file')
    export_parser.add_argument('layer', help='Layer name to export')
    export_parser.add_argument('output', help='Output GeoJSON file path')
    
    # Convert to AIS command
    ais_parser = subparsers.add_parser('to-ais', help='Convert point layer to AIS CSV')
    ais_parser.add_argument('gpkg', help='Path to GeoPackage file')
    ais_parser.add_argument('layer', help='Point layer name to convert')
    ais_parser.add_argument('output', help='Output CSV file path')
    ais_parser.add_argument('--mmsi-field', help='Field name containing MMSI values')
    ais_parser.add_argument('--timestamp-field', help='Field name containing timestamps')
    ais_parser.add_argument('--speed-field', help='Field name containing speed values')
    ais_parser.add_argument('--heading-field', help='Field name containing heading values')
    ais_parser.add_argument('--vessel-type-field', help='Field name containing vessel type')
    
    args = parser.parse_args()
    
    if not GEOPANDAS_AVAILABLE:
        return
    
    if args.command == 'info':
        list_gpkg_info(args.gpkg)
    
    elif args.command == 'export-geojson':
        export_to_geojson(args.gpkg, args.layer, args.output)
    
    elif args.command == 'to-ais':
        convert_to_ais_csv(
            args.gpkg, args.layer, args.output,
            mmsi_field=args.mmsi_field,
            timestamp_field=args.timestamp_field,
            speed_field=args.speed_field,
            heading_field=args.heading_field,
            vessel_type_field=args.vessel_type_field
        )
    
    else:
        parser.print_help()


if __name__ == "__main__":
    main()