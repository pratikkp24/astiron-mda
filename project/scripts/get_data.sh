#!/bin/bash
#
# Data acquisition script for MDA pipeline.
# Contains commented examples for downloading satellite imagery and AIS data.
# This script should be run on a machine with internet access, then data copied to the offline environment.
#

# NOTE: This script contains examples only. All downloads are commented out to maintain offline-first operation.
# Uncomment and modify as needed when running on an internet-connected machine.

set -e

echo "MDA Data Acquisition Script"
echo "=========================="
echo "This script provides examples for downloading data. All commands are commented for offline safety."
echo ""

# Create input directories
mkdir -p input/eo input/sar input/ais

echo "Data directories created:"
echo "  input/eo/     - Place Sentinel-2 EO images (JP2/GeoTIFF)"
echo "  input/sar/    - Place Sentinel-1 SAR images (GeoTIFF)"
echo "  input/ais/    - Place AIS CSV files"
echo ""

# Sentinel-2 EO Data Examples
echo "# Sentinel-2 EO Data Sources:"
echo "# 1. Copernicus Data Space Ecosystem: https://dataspace.copernicus.eu/"
echo "# 2. AllenAI Vessel Detection Dataset: https://zenodo.org/record/1344471"
echo "# 3. Training datasets from academic papers"
echo ""
echo "# Example download commands (COMMENTED FOR OFFLINE SAFETY):"
echo "# wget -O input/eo/sentinel2_sample.jp2 'https://example.com/sentinel2_data'"
echo "# curl -o input/eo/vessel_training.tif 'https://zenodo.org/record/1344471/files/sample.tif'"
echo ""

# Sentinel-1 SAR Data Examples
echo "# Sentinel-1 SAR Data Sources:"
echo "# 1. Copernicus Data Space Ecosystem: https://dataspace.copernicus.eu/"
echo "# 2. IUU xView Challenge Dataset: https://iuu.xview.us/"
echo "# 3. ESA Sentinel Hub: https://www.sentinel-hub.com/"
echo ""
echo "# Example download commands (COMMENTED FOR OFFLINE SAFETY):"
echo "# wget -O input/sar/sentinel1_sample.tiff 'https://example.com/sentinel1_data'"
echo "# curl -o input/sar/sar_training.tif 'https://iuu.xview.us/sample.tif'"
echo ""

# AIS Data Examples
echo "# AIS Data Sources:"
echo "# 1. MarineCadastre: https://marinecadastre.gov/ais/"
echo "# 2. Global Fishing Watch: https://globalfishingwatch.org/"
echo "# 3. Spire Maritime API: https://spire.com/maritime/"
echo ""
echo "# Example download commands (COMMENTED FOR OFFLINE SAFETY):"
echo "# wget -O input/ais/ais_sample.csv 'https://marinecadastre.gov/ais/sample.csv'"
echo "# curl -o input/ais/fishing_vessels.csv 'https://globalfishingwatch.org/sample.csv'"
echo ""

# Land mask data
echo "# Land Mask Data (for preprocessing):"
echo "# Natural Earth 10m coastlines: https://www.naturalearthdata.com/"
echo "# Example download (COMMENTED FOR OFFLINE SAFETY):"
echo "# wget -O coastlines.zip 'https://www.naturalearthdata.com/http//www.naturalearthdata.com/download/10m/physical/ne_10m_coastline.zip'"
echo "# unzip coastlines.zip -d input/"
echo ""

# Create sample AIS data for testing
echo "Creating sample AIS data for testing..."
cat > input/ais/ais.csv << 'EOF'
mmsi,timestamp,latitude,longitude,speed,heading,vessel_type
123456789,2024-01-15T10:00:00Z,37.7749,-122.4194,12.5,045,Cargo
987654321,2024-01-15T10:05:00Z,37.7849,-122.4094,8.2,090,Tanker
456789123,2024-01-15T10:10:00Z,37.7649,-122.4294,15.1,180,Fishing
789123456,2024-01-15T10:15:00Z,37.7949,-122.4394,6.8,270,Pleasure
321654987,2024-01-15T10:20:00Z,37.7549,-122.4494,22.3,315,Cargo
654987321,2024-01-15T10:25:00Z,37.7449,-122.4594,11.7,030,Tanker
147258369,2024-01-15T10:30:00Z,37.7349,-122.4694,9.4,120,Fishing
258369147,2024-01-15T10:35:00Z,37.7249,-122.4794,18.6,210,Cargo
369147258,2024-01-15T10:40:00Z,37.7149,-122.4894,7.2,300,Pleasure
741852963,2024-01-15T10:45:00Z,37.7049,-122.4994,13.8,060,Tanker
EOF

echo "Sample AIS data created: input/ais/ais.csv"
echo ""

echo "Data acquisition setup complete!"
echo ""
echo "Next steps:"
echo "1. On an internet-connected machine, uncomment and run the download commands above"
echo "2. Copy the downloaded data to the input/ directories"
echo "3. Run the MDA pipeline with: ./scripts/run_local.sh"
echo ""
echo "For ONNX models:"
echo "1. Place EO detection model at: detect_eo/models/eo_model.onnx"
echo "2. Place SAR detection model at: detect_sar/models/sar_model.onnx"
echo "3. Set USE_ONNX=true in .env file"
