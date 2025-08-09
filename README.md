# Astiron MDA - Maritime Domain Awareness Prototype

<!-- Verified by Devin AI - repository access and linting functionality confirmed -->

A fully offline, dockerized solution for maritime vessel detection and risk assessment using satellite imagery and AIS data correlation.

## 🚀 Quick Start

```bash
# Navigate to project directory
cd project/

# Set up sample data
./scripts/get_data.sh

# Run the complete pipeline
./scripts/run_local.sh

# View results in web interface
open ui/index.html
```

## 📋 Overview

This system implements a complete Maritime Domain Awareness (MDA) pipeline that:

- **Detects vessels** in Electro-Optical (EO) and Synthetic Aperture Radar (SAR) satellite imagery
- **Correlates detections** with Automatic Identification System (AIS) data
- **Identifies dark vessels** (unmatched detections with high risk scores)
- **Interpolates vessel tracks** using AIS position data
- **Generates standardized outputs** in GeoJSON, Shapefile, and CSV formats

### Key Features

- ✅ **Fully Offline**: No internet requests at runtime
- ✅ **Dockerized**: Four-service architecture with `network_mode: "none"`
- ✅ **ONNX Ready**: Plug-and-play model support with deterministic fallbacks
- ✅ **Standards Compliant**: EPSG:4326 outputs, no overlapping bounding boxes
- ✅ **Configurable**: YAML-based thresholds and parameters
- ✅ **Evaluation Ready**: Offline packaging and deployment support

## 🏗️ Architecture

```
┌─────────────┐    ┌──────────────┐    ┌─────────────────┐
│ Preprocess  │───▶│ EO Detection │───▶│                 │
│ Service     │    │ Service      │    │  Postprocess    │
└─────────────┘    └──────────────┘    │  Service        │
                                       │                 │
┌─────────────┐    ┌──────────────┐    │  • Correlation  │
│ Input Data  │───▶│ SAR Detection│───▶│  • Risk Scoring │
│ (EO/SAR/AIS)│    │ Service      │    │  • Interpolation│
└─────────────┘    └──────────────┘    │  • Output Gen   │
                                       └─────────────────┘
```

### Services

1. **Preprocess**: Image indexing, CRS validation, tiling preparation
2. **EO Detection**: Vessel detection in optical imagery
3. **SAR Detection**: Vessel detection in radar imagery  
4. **Postprocess**: AIS correlation, risk assessment, output generation

## 📁 Project Structure

```
project/
├── docker-compose.yml          # Service orchestration
├── .env                        # Environment configuration
├── configs/config.yaml         # Pipeline parameters
├── input/                      # Input data directory
│   ├── eo/                     # Sentinel-2 EO images (JP2/GeoTIFF)
│   ├── sar/                    # Sentinel-1 SAR images (GeoTIFF)
│   └── ais/ais.csv            # AIS vessel position data
├── output/                     # Generated outputs (per RUN_ID)
├── common/                     # Shared utilities
├── preprocess/                 # Preprocessing service
├── detect_eo/                  # EO detection service
├── detect_sar/                 # SAR detection service
├── postprocess/                # Postprocessing service
├── scripts/                    # Utility scripts
├── ui/                         # Web visualization interface
└── docs/                       # Documentation
```

## 🔧 Setup & Installation

### Prerequisites

- Docker and Docker Compose
- 8GB+ RAM recommended
- 10GB+ disk space for images and data

### Data Preparation

1. **Place satellite imagery** in the input directories:
   ```bash
   # EO imagery (Sentinel-2)
   cp your_eo_images.jp2 project/input/eo/
   
   # SAR imagery (Sentinel-1)  
   cp your_sar_images.tif project/input/sar/
   ```

2. **Prepare AIS data** in CSV format:
   ```csv
   mmsi,timestamp,latitude,longitude,speed,heading,vessel_type
   123456789,2024-01-15T10:00:00Z,37.7749,-122.4194,12.5,045,Cargo
   ```

3. **Optional: Add ONNX models** for production accuracy:
   ```bash
   # EO detection model
   cp eo_model.onnx project/detect_eo/models/
   
   # SAR detection model
   cp sar_model.onnx project/detect_sar/models/
   
   # Enable ONNX mode
   echo "USE_ONNX=true" >> project/.env
   ```

## 🚀 Running the Pipeline

### Method 1: Automated Script (Recommended)

```bash
cd project/
./scripts/run_local.sh
```

### Method 2: Manual Docker Compose

```bash
cd project/

# Build all services
docker-compose build

# Run pipeline in sequence
docker-compose up preprocess
docker-compose up detect_eo detect_sar  
docker-compose up postprocess

# Cleanup
docker-compose down --remove-orphans
```

### Method 3: Individual Services

```bash
# Run services individually for debugging
docker-compose up preprocess
docker-compose up detect_eo
docker-compose up detect_sar
docker-compose up postprocess
```

## 📊 Outputs

All outputs are generated in `output/<RUN_ID>/`:

### Required Files

- **`detections.geojson`**: All vessel detections in GeoJSON format
- **`correlation.csv`**: Detections matched with AIS data
- **`interpolation.csv`**: Interpolated vessel track points
- **`artifact.json`**: Run metadata and file checksums
- **`<RUN_ID>_detections_shp.zip`**: Shapefile archive (per-image shapefiles)

### Shapefile Structure

Individual shapefiles per image (`IMG_<image_id>.shp`) with attributes:
- `id`: Detection ID
- `src`: Source (EO/SAR)  
- `image_id`: Source image identifier
- `score`: Detection confidence
- `ts`: Timestamp

## 🎯 Risk Assessment

Unmatched detections are classified into risk buckets:

- **Low Risk** (≤29): Likely legitimate vessels with low suspicion
- **Suspicious** (30-69): Vessels requiring further investigation  
- **Dark Vessels** (≥70): High-risk unmatched detections

Risk scores are calculated based on:
- Detection confidence
- Source type (SAR detections get slight boost)
- AIS correlation failure
- Additional contextual factors

## 🌐 Web Visualization

Open `ui/index.html` in a web browser to view results:

1. **Copy detection results** to the UI data directory:
   ```bash
   cp output/<RUN_ID>/detections.geojson ui/data/
   ```

2. **Open the interface**:
   ```bash
   open ui/index.html
   # or
   python -m http.server 8000 -d ui/
   ```

3. **Features**:
   - Interactive map with detection overlays
   - Color-coded by source (EO/SAR) and risk level
   - Click detections for detailed information
   - Statistics sidebar with counts and metrics

## ⚙️ Configuration

Edit `configs/config.yaml` to adjust pipeline parameters:

```yaml
time_window_min: 5              # AIS correlation time window (minutes)
spatial_window_km: 5            # AIS correlation spatial window (km)
min_ship_eo_m: 20              # Minimum EO vessel size (meters)
min_ship_sar_m: 15             # Minimum SAR vessel size (meters)
risk_cutoffs:
  low_max: 29                   # Low risk threshold
  suspicious_max: 69            # Suspicious risk threshold
```

Environment variables in `.env`:
```bash
USE_ONNX=false                  # Enable ONNX models
AIS_TIME_WINDOW_MIN=5          # Override config values
AIS_SPATIAL_WINDOW_KM=5
RISK_LOW_MAX=29
RISK_SUS_MAX=69
```

## 🛠️ Utility Scripts

### Data Management

```bash
# Get sample data and setup instructions
./scripts/get_data.sh

# Work with GeoPackage files
./scripts/gpkg_tools.py info data.gpkg
./scripts/gpkg_tools.py export-geojson data.gpkg vessels vessels.geojson
./scripts/gpkg_tools.py to-ais data.gpkg points ais_output.csv
```

### ONNX Model Integration

1. **Place models** in the appropriate directories:
   - EO model: `detect_eo/models/eo_model.onnx`
   - SAR model: `detect_sar/models/sar_model.onnx`

2. **Enable ONNX mode**:
   ```bash
   export USE_ONNX=true
   # or edit .env file
   ```

3. **Model requirements**:
   - EO: YOLOv8-style object detection (input: RGB image, output: bounding boxes)
   - SAR: UNet-style segmentation (input: single-band image, output: binary mask)

## 📦 Offline Deployment

For evaluation in offline environments:

### 1. Export Docker Images

```bash
# Save all images to tar files
docker save astiron-mda_preprocess:latest > mda_preprocess.tar
docker save astiron-mda_detect_eo:latest > mda_detect_eo.tar  
docker save astiron-mda_detect_sar:latest > mda_detect_sar.tar
docker save astiron-mda_postprocess:latest > mda_postprocess.tar

# Or save all at once
docker save $(docker images --format "table {{.Repository}}:{{.Tag}}" | grep astiron-mda) > mda_all_images.tar
```

### 2. Transfer to Offline Environment

```bash
# Copy images and project files
scp mda_*.tar user@offline-machine:/path/to/deployment/
scp -r project/ user@offline-machine:/path/to/deployment/
```

### 3. Load and Run on Offline Machine

```bash
# Load Docker images
docker load < mda_preprocess.tar
docker load < mda_detect_eo.tar
docker load < mda_detect_sar.tar  
docker load < mda_postprocess.tar

# Run pipeline
cd project/
./scripts/run_local.sh
```

## 🧪 Testing & Validation

### Smoke Test

```bash
# Run with sample data to verify pipeline
cd project/
./scripts/get_data.sh  # Creates sample AIS data
./scripts/run_local.sh

# Check outputs
ls -la output/RUN_*/
```

### Expected Results

A successful run should produce:
- ≥20 total detections (mix of EO and SAR)
- At least 1 matched vessel (correlated with AIS)
- At least 1 dark vessel (unmatched, high risk)
- All required output files present and non-empty
- Shapefiles that open correctly in QGIS

### Validation Checklist

- [ ] Pipeline runs completely offline (network_mode: "none")
- [ ] All required output files generated
- [ ] No overlapping bounding boxes per image
- [ ] Shapefiles use EPSG:4326 projection
- [ ] GeoJSON validates against schema
- [ ] Web interface displays detections correctly
- [ ] Risk assessment produces all three categories

## 🔍 Troubleshooting

### Common Issues

**Pipeline fails with "preprocessing results not found"**
- Ensure preprocess service completes successfully
- Check Docker logs: `docker-compose logs preprocess`

**No detections generated**
- Verify input images are in correct format and location
- Check detection service logs for errors
- Ensure minimum size thresholds are appropriate

**Web interface shows "Could not load detection data"**
- Copy `detections.geojson` to `ui/data/` directory
- Serve UI through HTTP server, not file:// protocol

**Shapefile errors in QGIS**
- Verify GeoPandas is installed in postprocess container
- Check that field names are ≤10 characters
- Ensure EPSG:4326 projection is set correctly

### Debug Mode

Run individual services with verbose logging:

```bash
# Enable debug logging
export LOG_LEVEL=DEBUG

# Run single service
docker-compose up preprocess
docker-compose logs preprocess
```

## 📈 Performance Notes

- **Memory**: 8GB+ recommended for large imagery
- **Processing Time**: ~5-15 minutes for typical dataset
- **Storage**: ~1GB per run for outputs
- **Scalability**: Designed for evaluation datasets, not production scale

## 🤝 Contributing

This is a prototype system for evaluation. For production deployment:

1. Replace deterministic placeholders with trained ONNX models
2. Implement proper cloud/land masking
3. Add robust error handling and logging
4. Optimize for larger datasets and parallel processing
5. Implement proper track interpolation (Kalman filtering)

## 📄 License

This project is developed for the Maritime Domain Awareness challenge (PS-09).
See individual component licenses for third-party dependencies.

## 📞 Support

For technical issues or questions about this implementation, please refer to:
- `docs/PS-09.txt` for detailed requirements
- Docker Compose logs for runtime issues
- Individual service documentation in respective directories

---

**Astiron MDA v1.0** - Maritime Domain Awareness Prototype  
Built for PS-09 Stage-1 Evaluation
