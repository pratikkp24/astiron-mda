/**
 * Astiron MDA Web Application
 * Displays vessel detection results on an interactive map
 */

class MDAViewer {
    constructor() {
        this.map = null;
        this.detectionLayer = null;
        this.data = null;
        this.stats = {
            total: 0,
            eo: 0,
            sar: 0,
            lowRisk: 0,
            suspicious: 0,
            dark: 0
        };
        
        this.init();
    }
    
    init() {
        this.initMap();
        this.loadData();
    }
    
    initMap() {
        // Initialize map centered on San Francisco Bay (default location)
        this.map = L.map('map').setView([37.7749, -122.4194], 10);
        
        // Add OpenStreetMap tiles (works offline if cached)
        L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
            attribution: '© OpenStreetMap contributors',
            maxZoom: 18
        }).addTo(this.map);
        
        // Create layer group for detections
        this.detectionLayer = L.layerGroup().addTo(this.map);
        
        console.log('Map initialized');
    }
    
    async loadData() {
        this.showLoading(true);
        
        try {
            // Try to load detections.geojson from the data directory
            const response = await fetch('data/detections.geojson');
            
            if (!response.ok) {
                throw new Error(`HTTP ${response.status}: ${response.statusText}`);
            }
            
            this.data = await response.json();
            this.processData();
            this.renderDetections();
            this.updateStats();
            this.showMessage('Detections loaded successfully!', 'success');
            
        } catch (error) {
            console.error('Error loading data:', error);
            this.showMessage(
                'Could not load detection data. Please ensure detections.geojson is available in the data/ directory.',
                'error'
            );
        } finally {
            this.showLoading(false);
        }
    }
    
    processData() {
        if (!this.data || !this.data.features) {
            return;
        }
        
        // Reset stats
        this.stats = {
            total: 0,
            eo: 0,
            sar: 0,
            lowRisk: 0,
            suspicious: 0,
            dark: 0
        };
        
        // Process each detection
        this.data.features.forEach(feature => {
            const props = feature.properties;
            
            this.stats.total++;
            
            // Count by source
            if (props.source === 'EO') {
                this.stats.eo++;
            } else if (props.source === 'SAR') {
                this.stats.sar++;
            }
            
            // Count by risk bucket
            const riskBucket = props.risk_bucket;
            if (riskBucket === 'Low') {
                this.stats.lowRisk++;
            } else if (riskBucket === 'Suspicious') {
                this.stats.suspicious++;
            } else if (riskBucket === 'Dark') {
                this.stats.dark++;
            }
        });
        
        console.log('Data processed:', this.stats);
    }
    
    renderDetections() {
        if (!this.data || !this.data.features) {
            return;
        }
        
        // Clear existing detections
        this.detectionLayer.clearLayers();
        
        const bounds = [];
        
        // Add each detection to the map
        this.data.features.forEach(feature => {
            const geometry = feature.geometry;
            const props = feature.properties;
            
            if (geometry.type === 'Polygon' && geometry.coordinates && geometry.coordinates[0]) {
                // Convert polygon coordinates to Leaflet format
                const coords = geometry.coordinates[0].map(coord => [coord[1], coord[0]]); // [lat, lon]
                
                // Create polygon
                const polygon = L.polygon(coords, {
                    color: this.getDetectionColor(props),
                    fillColor: this.getDetectionColor(props),
                    fillOpacity: 0.3,
                    weight: 2
                });
                
                // Create popup content
                const popupContent = this.createPopupContent(props);
                polygon.bindPopup(popupContent);
                
                // Add to layer
                this.detectionLayer.addLayer(polygon);
                
                // Add bounds for auto-fitting
                coords.forEach(coord => bounds.push(coord));
            }
        });
        
        // Fit map to show all detections
        if (bounds.length > 0) {
            this.map.fitBounds(bounds, { padding: [20, 20] });
        }
        
        console.log(`Rendered ${this.data.features.length} detections`);
    }
    
    getDetectionColor(props) {
        // Color by source first, then by risk if available
        if (props.risk_bucket) {
            switch (props.risk_bucket) {
                case 'Low': return '#2ecc71';
                case 'Suspicious': return '#f39c12';
                case 'Dark': return '#e74c3c';
                default: return '#95a5a6';
            }
        }
        
        // Fallback to source-based coloring
        switch (props.source) {
            case 'EO': return '#3498db';
            case 'SAR': return '#e74c3c';
            default: return '#95a5a6';
        }
    }
    
    createPopupContent(props) {
        const content = document.createElement('div');
        content.innerHTML = `
            <h4>Vessel Detection</h4>
            <table style="font-size: 12px;">
                <tr><td><strong>ID:</strong></td><td>${props.id || 'N/A'}</td></tr>
                <tr><td><strong>Source:</strong></td><td>${props.source || 'N/A'}</td></tr>
                <tr><td><strong>Score:</strong></td><td>${props.score ? props.score.toFixed(3) : 'N/A'}</td></tr>
                <tr><td><strong>Image ID:</strong></td><td>${props.image_id || 'N/A'}</td></tr>
                ${props.risk_score ? `<tr><td><strong>Risk Score:</strong></td><td>${props.risk_score.toFixed(1)}</td></tr>` : ''}
                ${props.risk_bucket ? `<tr><td><strong>Risk Level:</strong></td><td>${props.risk_bucket}</td></tr>` : ''}
                ${props.timestamp ? `<tr><td><strong>Timestamp:</strong></td><td>${props.timestamp}</td></tr>` : ''}
            </table>
        `;
        return content;
    }
    
    updateStats() {
        document.getElementById('total-count').textContent = this.stats.total;
        document.getElementById('eo-count').textContent = this.stats.eo;
        document.getElementById('sar-count').textContent = this.stats.sar;
        document.getElementById('low-risk-count').textContent = this.stats.lowRisk;
        document.getElementById('suspicious-count').textContent = this.stats.suspicious;
        document.getElementById('dark-count').textContent = this.stats.dark;
    }
    
    showLoading(show) {
        const loadingEl = document.getElementById('loading');
        loadingEl.style.display = show ? 'block' : 'none';
    }
    
    showMessage(message, type = 'info') {
        const messagesEl = document.getElementById('messages');
        const messageEl = document.createElement('div');
        messageEl.className = type;
        messageEl.textContent = message;
        
        messagesEl.appendChild(messageEl);
        
        // Auto-remove success messages after 5 seconds
        if (type === 'success') {
            setTimeout(() => {
                if (messageEl.parentNode) {
                    messageEl.parentNode.removeChild(messageEl);
                }
            }, 5000);
        }
    }
}

// Initialize the application when the page loads
document.addEventListener('DOMContentLoaded', () => {
    console.log('Initializing MDA Viewer...');
    new MDAViewer();
});