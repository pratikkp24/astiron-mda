#!/bin/bash
#
# Local execution script for the MDA pipeline.
# Builds and runs all services in the correct order.
#

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${GREEN}Starting Astiron MDA Pipeline${NC}"

# Check if we're in the right directory
if [ ! -f "docker-compose.yml" ]; then
    echo -e "${RED}Error: docker-compose.yml not found. Please run from project directory.${NC}"
    exit 1
fi

# Generate RUN_ID if not set
if [ -z "$RUN_ID" ]; then
    export RUN_ID="RUN_$(hostname)_$(date +%Y%m%d_%H%M%S)"
fi

echo -e "${YELLOW}Run ID: $RUN_ID${NC}"

# Clean up any previous runs
echo -e "${YELLOW}Cleaning up previous containers...${NC}"
docker compose down --remove-orphans 2>/dev/null || true

# Build all services
echo -e "${YELLOW}Building Docker images...${NC}"
docker compose build

# Run the pipeline
echo -e "${YELLOW}Running preprocessing...${NC}"
docker compose up preprocess

echo -e "${YELLOW}Running detection services...${NC}"
docker compose up detect_eo detect_sar

echo -e "${YELLOW}Running postprocessing...${NC}"
docker compose up postprocess

# Clean up containers
echo -e "${YELLOW}Cleaning up containers...${NC}"
docker compose down --remove-orphans

# Check outputs
OUTPUT_DIR="output/$RUN_ID"
if [ -d "$OUTPUT_DIR" ]; then
    echo -e "${GREEN}Pipeline completed successfully!${NC}"
    echo -e "${GREEN}Outputs available in: $OUTPUT_DIR${NC}"

    # List key output files
    echo -e "${YELLOW}Generated files:${NC}"
    ls -la "$OUTPUT_DIR"

    # Check for required files
    REQUIRED_FILES=("detections.geojson" "correlation.csv" "interpolation.csv" "artifact.json")
    for file in "${REQUIRED_FILES[@]}"; do
        if [ -f "$OUTPUT_DIR/$file" ]; then
            echo -e "${GREEN}✓ $file${NC}"
        else
            echo -e "${RED}✗ $file (missing)${NC}"
        fi
    done

    # Check for shapefile ZIP
    if ls "$OUTPUT_DIR"/*_detections_shp.zip 1> /dev/null 2>&1; then
        echo -e "${GREEN}✓ Shapefile archive${NC}"
    else
        echo -e "${RED}✗ Shapefile archive (missing)${NC}"
    fi

else
    echo -e "${RED}Pipeline failed - no output directory found${NC}"
    exit 1
fi

echo -e "${GREEN}MDA Pipeline execution complete!${NC}"
