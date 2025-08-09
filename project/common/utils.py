"""Common utilities for the MDA pipeline."""

import json
import csv
import hashlib
import os
from datetime import datetime
from typing import Dict, List, Any, Tuple
import yaml


def load_config(config_path: str = "/app/configs/config.yaml") -> Dict[str, Any]:
    """Load configuration from YAML file."""
    with open(config_path, 'r') as f:
        return yaml.safe_load(f)


def write_json(data: Dict[str, Any], filepath: str) -> None:
    """Write data to JSON file."""
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    with open(filepath, 'w') as f:
        json.dump(data, f, indent=2)


def write_csv(data: List[Dict[str, Any]], filepath: str, fieldnames: List[str]) -> None:
    """Write data to CSV file."""
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    with open(filepath, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(data)


def read_csv(filepath: str) -> List[Dict[str, Any]]:
    """Read CSV file and return list of dictionaries."""
    if not os.path.exists(filepath):
        return []
    
    with open(filepath, 'r') as f:
        reader = csv.DictReader(f)
        return list(reader)


def calculate_file_hash(filepath: str) -> str:
    """Calculate SHA256 hash of a file."""
    if not os.path.exists(filepath):
        return ""
    
    sha256_hash = hashlib.sha256()
    with open(filepath, "rb") as f:
        for byte_block in iter(lambda: f.read(4096), b""):
            sha256_hash.update(byte_block)
    return sha256_hash.hexdigest()


def create_manifest(run_id: str, output_dir: str, config: Dict[str, Any]) -> Dict[str, Any]:
    """Create artifact manifest."""
    manifest = {
        "run_id": run_id,
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "thresholds": {
            "time_window_min": config.get("time_window_min", 5),
            "spatial_window_km": config.get("spatial_window_km", 5),
            "min_ship_eo_m": config.get("min_ship_eo_m", 20),
            "min_ship_sar_m": config.get("min_ship_sar_m", 15),
            "risk_cutoffs": config.get("risk_cutoffs", {"low_max": 29, "suspicious_max": 69})
        },
        "versions": {
            "pipeline": "1.0.0",
            "python": "3.10"
        },
        "files": {},
        "counts": {
            "total_detections": 0,
            "eo_detections": 0,
            "sar_detections": 0,
            "matched_vessels": 0,
            "dark_vessels": 0
        }
    }
    
    # Calculate file hashes for key outputs
    output_files = [
        "detections.geojson",
        "correlation.csv", 
        "interpolation.csv"
    ]
    
    for filename in output_files:
        filepath = os.path.join(output_dir, filename)
        if os.path.exists(filepath):
            manifest["files"][filename] = {
                "size_bytes": os.path.getsize(filepath),
                "sha256": calculate_file_hash(filepath)
            }
    
    return manifest


def get_risk_bucket(score: float, config: Dict[str, Any]) -> str:
    """Determine risk bucket based on score and thresholds."""
    risk_cutoffs = config.get("risk_cutoffs", {"low_max": 29, "suspicious_max": 69})
    
    if score <= risk_cutoffs["low_max"]:
        return "Low"
    elif score <= risk_cutoffs["suspicious_max"]:
        return "Suspicious"
    else:
        return "Dark"


def ensure_dir(path: str) -> None:
    """Ensure directory exists."""
    os.makedirs(path, exist_ok=True)


def get_run_id() -> str:
    """Get run ID from environment or generate one."""
    run_id = os.getenv("RUN_ID")
    if not run_id:
        hostname = os.getenv("HOSTNAME", "unknown")
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        run_id = f"RUN_{hostname}_{timestamp}"
    return run_id