# Western US House-Hunting GIS Visualization — Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a web-based interactive map showing where in the western US all four livability criteria overlap (low dust mites, cool summers, near airports, near Costco).

**Architecture:** Python script queries Google Earth Engine for climate/elevation data, applies thresholds in the cloud, downloads small GeoTIFFs directly (no Google Drive needed), converts to PNG overlays. User opens a Leaflet-based index.html to explore the map with toggleable layers.

**Tech Stack:** Python 3.9+, `earthengine-api`, `rasterio`, `numpy`, `Pillow`, `requests`; Leaflet.js (CDN); no routing APIs.

**Spec deviations:**
1. **Direct download instead of Drive export:** The spec calls for `ee.batch.Export.image.toDrive()`. Research confirmed `ee.Image.getDownloadURL()` works for files <32 MB / 10000x10000 pixels. At ~5km resolution, our layers are ~1000x800 pixels (~1-2 MB each), well within limits. Eliminates the Google Drive prerequisite.
2. **Buffer layers computed in GEE as rasters:** The spec says to generate airport/Costco buffer polygons locally as GeoJSON using geopandas/shapely. Instead, we create point features in GEE, buffer and rasterize them in the cloud alongside the climate layers. This eliminates geopandas/shapely dependencies and keeps the pipeline uniform. Leaflet draws circle markers from point GeoJSON for display; the raster buffers are used for the AND intersection.
3. **File structure split:** The spec shows a single `process.py`. The plan splits into `gee_layers.py`, `make_tiles.py`, `export_points.py`, and `process.py` (orchestrator) for clarity.

---

## Chunk 1: Project Setup & Static Data

### Task 1: Project Scaffolding

**Files:**
- Create: `config.py`
- Create: `requirements.txt`
- Modify: `.gitignore`

- [ ] **Step 1: Create `config.py`**

```python
"""Configurable thresholds and settings for the house-hunting GIS pipeline."""

# Dust mite hostility thresholds
ELEVATION_MIN_FT = 5000
HUMIDITY_MAX_PCT = 50

# Summer heat threshold (average of July + August daily high)
SUMMER_TMAX_MAX_F = 85

# Proximity radius estimates (straight-line, miles)
AIRPORT_RADIUS_MI = 100
COSTCO_RADIUS_MI = 75

# Airport minimum traffic (annual passenger boardings)
AIRPORT_MIN_ENPLANEMENTS = 100000

# Western US states (FIPS codes for GEE TIGER filter)
WESTERN_STATE_FIPS = [
    '04',  # AZ
    '06',  # CA
    '08',  # CO
    '16',  # ID
    '30',  # MT
    '32',  # NV
    '35',  # NM
    '41',  # OR
    '49',  # UT
    '53',  # WA
    '56',  # WY
]

# GEE export settings
EXPORT_SCALE_M = 5000  # ~5km resolution
EXPORT_CRS = 'EPSG:4326'

# Layer colors (RGBA) for PNG overlays
LAYER_COLORS = {
    'dust_mite':      (138,  43, 226, 140),  # purple, semi-transparent
    'summer_heat':    (255, 140,   0, 140),  # orange
    'airport_buffer': ( 30, 144, 255, 100),  # blue, more transparent
    'costco_buffer':  (255,  20, 147, 100),  # pink
    'candidate':      (  0, 200,   0, 160),  # green, more opaque
}
```

- [ ] **Step 2: Create `requirements.txt`**

```
earthengine-api>=1.4.0
rasterio>=1.3.0
numpy>=1.24.0
Pillow>=10.0.0
requests>=2.28.0
```

- [ ] **Step 3: Update `.gitignore`**

Append to existing `.gitignore`:

```
output/
__pycache__/
*.pyc
.env
```

- [ ] **Step 4: Commit**

```bash
git add config.py requirements.txt .gitignore
git commit -m "feat: add project scaffolding — config, requirements, gitignore"
```

---

### Task 2: Bundle Static Data Files

**Files:**
- Create: `data/airports.csv`
- Create: `data/costco.csv`
- Create: `data/states.geojson`

- [ ] **Step 1: Create `data/airports.csv`**

FAA CY2024 airports with >= 100k enplanements in the 11 western states. 55 airports. CSV with columns: `iata,name,city,state,lat,lon,enplanements`

Source data from FAA CY2024 Preliminary Commercial Service Enplanement Data. Coordinates from standard aviation databases (OurAirports/FAA NASR).

Full CSV content provided in implementation — too large for plan. Key airports include:
- DEN (39.8561, -104.6737) — 40M enplanements
- LAX (33.9425, -118.4081) — 37.7M
- LAS (36.0801, -115.1522) — 28.2M
- PHX (33.4373, -112.0078) — 25.6M
- SEA (47.4502, -122.3088) — 25.4M
- SFO (37.6213, -122.3790) — 25.1M
- SLC (40.7884, -111.9778) — 13.5M
- ...through to HLN (46.6068, -111.9827) — 101k

- [ ] **Step 2: Create `data/costco.csv`**

~236 Costco warehouse locations in 10 western states (WY has 0). CSV with columns: `city,state,lat,lon`

The raw address data needs geocoding. During implementation:
1. Use the US Census Bureau Geocoder (https://geocoding.geo.gov/geocoder/) — free, no API key, batch mode
2. Or use `geopy` with Nominatim (free, 1 req/sec) to geocode each address
3. Save results to `data/costco.csv` with lat/lon columns

The geocoding is a one-time data prep step. The resulting CSV is committed to the repo so future runs don't need to re-geocode.

- [ ] **Step 3: Create `data/states.geojson`**

Download Census TIGER/Line 2024 state boundaries, filter to 11 western states, save as GeoJSON. This file is used for the Leaflet base layer display only (GEE uses its own built-in TIGER dataset for clipping).

During implementation:
1. Download from Census Bureau: `https://www2.census.gov/geo/tiger/TIGER2024/STATE/tl_2024_us_state.zip`
2. Filter to the 11 FIPS codes
3. Simplify geometry (tolerance ~0.01 degrees) to keep file size under 1 MB
4. Save as `data/states.geojson`

Alternative: download a pre-simplified version from Natural Earth.

- [ ] **Step 4: Commit**

```bash
git add data/
git commit -m "feat: bundle static data — airports, costco locations, state boundaries"
```

---

## Chunk 2: GEE Processing

### Task 3: GEE Processing Script

**Files:**
- Create: `gee_layers.py` — all GEE logic: authenticate, process layers, download GeoTIFFs

This is the core of the pipeline. All raster processing happens in Google Earth Engine's cloud. The script downloads only the final binary GeoTIFFs (~1-2 MB each).

- [ ] **Step 1: Write GEE authentication + region setup**

```python
"""Google Earth Engine processing — compute all raster layers in the cloud."""

import csv
import os
import sys
import requests
import ee
import config


def authenticate():
    """Authenticate and initialize GEE. Prompts user if needed."""
    try:
        ee.Initialize(project='earthengine-legacy')
    except Exception:
        print("GEE authentication required. A browser window will open.")
        print("Follow the prompts to authorize access.")
        ee.Authenticate()
        ee.Initialize(project='earthengine-legacy')
    print("GEE authenticated successfully.")


def get_western_us_region():
    """Return the western US geometry from TIGER/2018/States."""
    states = ee.FeatureCollection('TIGER/2018/States')
    western = states.filter(ee.Filter.inList('STATEFP', config.WESTERN_STATE_FIPS))
    return western.geometry()
```

- [ ] **Step 2: Write elevation layer**

```python
def compute_elevation_layer(region):
    """Binary raster: 1 where elevation >= threshold, 0 elsewhere."""
    threshold_m = config.ELEVATION_MIN_FT * 0.3048  # feet to meters
    srtm = ee.Image('USGS/SRTMGL1_003').select('elevation')
    return srtm.gte(threshold_m).clip(region).rename('elevation_pass')
```

- [ ] **Step 3: Write humidity layer (Magnus formula)**

```python
def compute_humidity_layer(region):
    """Binary raster: 1 where max monthly RH < threshold, 0 elsewhere.

    Derives RH from PRISM dew point (tdmean) and air temp (tmean)
    using the Magnus formula. Computes RH for each month, takes the
    maximum across all 12 months (conservative: location must be dry
    year-round).
    """
    prism = ee.ImageCollection('OREGONSTATE/PRISM/Norm91m')

    def compute_monthly_rh(image):
        td = image.select('tdmean')
        t = image.select('tmean')
        e_td = td.multiply(17.625).divide(td.add(243.04)).exp()
        e_t = t.multiply(17.625).divide(t.add(243.04)).exp()
        rh = e_td.divide(e_t).multiply(100.0).clamp(0, 100)
        return rh.rename('rh')

    monthly_rh = prism.map(compute_monthly_rh)
    max_rh = monthly_rh.max()  # worst-case month
    return max_rh.lt(config.HUMIDITY_MAX_PCT).clip(region).rename('humidity_pass')
```

- [ ] **Step 4: Write dust mite hostility layer**

```python
def compute_dust_mite_layer(elevation_pass, humidity_pass):
    """Binary raster: 1 where BOTH elevation and humidity criteria are met."""
    return elevation_pass.And(humidity_pass).rename('dust_mite_pass')
```

- [ ] **Step 5: Write summer heat layer**

```python
def compute_summer_heat_layer(region):
    """Binary raster: 1 where avg July+Aug tmax < threshold, 0 elsewhere."""
    prism = ee.ImageCollection('OREGONSTATE/PRISM/Norm91m')
    july = prism.filter(ee.Filter.calendarRange(7, 7, 'month')).first().select('tmax')
    august = prism.filter(ee.Filter.calendarRange(8, 8, 'month')).first().select('tmax')
    avg_tmax_c = july.add(august).divide(2)
    # Convert threshold from F to C: (F - 32) * 5/9
    threshold_c = (config.SUMMER_TMAX_MAX_F - 32) * 5.0 / 9.0
    return avg_tmax_c.lt(threshold_c).clip(region).rename('summer_heat_pass')
```

- [ ] **Step 6: Write proximity buffer layers**

```python
def load_points_from_csv(csv_path, min_enplanements=None):
    """Load lat/lon points from a CSV file. Returns list of (lat, lon) tuples."""
    points = []
    with open(csv_path, 'r') as f:
        reader = csv.DictReader(f)
        for row in reader:
            if min_enplanements is not None and int(row['enplanements']) < min_enplanements:
                continue
            points.append((float(row['lat']), float(row['lon'])))
    return points


def compute_buffer_layer(points, radius_mi, region):
    """Binary raster: 1 within radius of any point, 0 elsewhere.

    Creates point features in GEE, buffers them, rasterizes the union.
    """
    radius_m = radius_mi * 1609.34  # miles to meters
    features = [ee.Feature(ee.Geometry.Point([lon, lat])) for lat, lon in points]
    fc = ee.FeatureCollection(features)
    buffered = fc.map(lambda f: f.buffer(radius_m))
    # Paint buffered features onto a blank image (1 inside buffers, 0 outside)
    blank = ee.Image(0).byte()
    painted = blank.paint(buffered, 1).clip(region)
    return painted.rename('buffer_pass')
```

- [ ] **Step 7: Write candidate zones + download logic**

```python
def compute_candidate_zones(dust_mite, summer_heat, airport_buf, costco_buf):
    """Binary raster: 1 where ALL four criteria are met."""
    return dust_mite.And(summer_heat).And(airport_buf).And(costco_buf).rename('candidate')


def download_layer(image, region, filename):
    """Download a single-band binary image as GeoTIFF via getDownloadURL."""
    output_dir = 'output'
    os.makedirs(output_dir, exist_ok=True)
    filepath = os.path.join(output_dir, filename)

    if os.path.exists(filepath) and '--force' not in sys.argv:
        print(f"  Skipping {filename} (already exists, use --force to regenerate)")
        return filepath

    url = image.getDownloadURL({
        'scale': config.EXPORT_SCALE_M,
        'crs': config.EXPORT_CRS,
        'region': region,
        'format': 'GEO_TIFF',
    })
    response = requests.get(url)
    response.raise_for_status()
    with open(filepath, 'wb') as f:
        f.write(response.content)
    print(f"  Downloaded {filename} ({len(response.content) / 1024:.0f} KB)")
    return filepath
```

- [ ] **Step 8: Write main orchestrator function**

```python
def process_all():
    """Run all GEE processing and download results."""
    print("Authenticating with Google Earth Engine...")
    authenticate()

    print("Loading western US region...")
    region = get_western_us_region()

    print("Processing elevation layer...")
    elevation = compute_elevation_layer(region)

    print("Processing humidity layer (12 monthly RH computations)...")
    humidity = compute_humidity_layer(region)

    print("Computing dust mite hostility layer...")
    dust_mite = compute_dust_mite_layer(elevation, humidity)

    print("Processing summer heat layer...")
    summer_heat = compute_summer_heat_layer(region)

    print("Processing airport proximity buffers...")
    airport_points = load_points_from_csv(
        'data/airports.csv',
        min_enplanements=config.AIRPORT_MIN_ENPLANEMENTS,
    )
    airport_buf = compute_buffer_layer(airport_points, config.AIRPORT_RADIUS_MI, region)
    print(f"  {len(airport_points)} airports loaded")

    print("Processing Costco proximity buffers...")
    costco_points = load_points_from_csv('data/costco.csv')
    costco_buf = compute_buffer_layer(costco_points, config.COSTCO_RADIUS_MI, region)
    print(f"  {len(costco_points)} Costco locations loaded")

    print("Computing candidate zones...")
    candidate = compute_candidate_zones(dust_mite, summer_heat, airport_buf, costco_buf)

    print("Downloading layers...")
    layers = {
        'dust_mite.tif': dust_mite,
        'summer_heat.tif': summer_heat,
        'airport_buffer.tif': airport_buf,
        'costco_buffer.tif': costco_buf,
        'candidate.tif': candidate,
    }
    for filename, image in layers.items():
        download_layer(image, region, filename)

    print("GEE processing complete.")


if __name__ == '__main__':
    process_all()
```

- [ ] **Step 9: Test GEE processing end-to-end**

Run: `python gee_layers.py`

Expected output:
```
Authenticating with Google Earth Engine...
GEE authenticated successfully.
Loading western US region...
Processing elevation layer...
Processing humidity layer (12 monthly RH computations)...
Computing dust mite hostility layer...
Processing summer heat layer...
Processing airport proximity buffers...
  55 airports loaded
Processing Costco proximity buffers...
  236 Costco locations loaded
Computing candidate zones...
Downloading layers...
  Downloaded dust_mite.tif (XXX KB)
  Downloaded summer_heat.tif (XXX KB)
  Downloaded airport_buffer.tif (XXX KB)
  Downloaded costco_buffer.tif (XXX KB)
  Downloaded candidate.tif (XXX KB)
GEE processing complete.
```

Verify `output/` contains 5 GeoTIFF files, each 1-2 MB.

- [ ] **Step 10: Commit**

```bash
git add gee_layers.py
git commit -m "feat: add GEE processing — elevation, humidity, heat, buffers, candidate zones"
```

---

## Chunk 3: Tile Generation & Main Script

### Task 4: GeoTIFF to PNG Conversion

**Files:**
- Create: `make_tiles.py` — converts binary GeoTIFFs to colored PNG image overlays for Leaflet

- [ ] **Step 1: Write PNG tile generator**

```python
"""Convert binary GeoTIFFs to colored PNG image overlays for Leaflet."""

import json
import os
import numpy as np
import rasterio
from PIL import Image
import config


def geotiff_to_png(tif_path, layer_name):
    """Convert a binary GeoTIFF to a colored PNG with transparency.

    Pixels with value 1 get the layer color. Pixels with value 0 or nodata
    are fully transparent. Returns the geographic bounds for Leaflet.
    """
    output_dir = 'output/tiles'
    os.makedirs(output_dir, exist_ok=True)

    with rasterio.open(tif_path) as src:
        data = src.read(1)  # single band
        bounds = src.bounds  # (left, bottom, right, top)
        nodata = src.nodata

    # Create RGBA image
    height, width = data.shape
    rgba = np.zeros((height, width, 4), dtype=np.uint8)

    # Apply color where data == 1
    color = config.LAYER_COLORS[layer_name]
    mask = (data == 1)
    if nodata is not None:
        mask = mask & (data != nodata)

    rgba[mask] = color

    # Save as PNG
    png_path = os.path.join(output_dir, f'{layer_name}.png')
    img = Image.fromarray(rgba, 'RGBA')
    img.save(png_path, 'PNG')
    print(f"  Created {png_path} ({os.path.getsize(png_path) / 1024:.0f} KB)")

    # Return bounds as [[south, west], [north, east]] for Leaflet
    return {
        'file': f'output/tiles/{layer_name}.png',
        'bounds': [[bounds.bottom, bounds.left], [bounds.top, bounds.right]],
    }


def generate_all_tiles():
    """Convert all GeoTIFFs in output/ to PNG overlays."""
    print("Generating PNG tile overlays...")
    layers_meta = {}

    layer_files = {
        'dust_mite': 'output/dust_mite.tif',
        'summer_heat': 'output/summer_heat.tif',
        'airport_buffer': 'output/airport_buffer.tif',
        'costco_buffer': 'output/costco_buffer.tif',
        'candidate': 'output/candidate.tif',
    }

    for layer_name, tif_path in layer_files.items():
        if not os.path.exists(tif_path):
            print(f"  Warning: {tif_path} not found, skipping")
            continue
        meta = geotiff_to_png(tif_path, layer_name)
        layers_meta[layer_name] = meta

    # Write metadata JSON for Leaflet
    meta_path = 'output/layers.json'
    with open(meta_path, 'w') as f:
        json.dump(layers_meta, f, indent=2)
    print(f"  Wrote layer metadata to {meta_path}")

    return layers_meta


if __name__ == '__main__':
    generate_all_tiles()
```

- [ ] **Step 2: Test tile generation**

Requires GeoTIFFs from Task 3. Run: `python make_tiles.py`

Expected: `output/tiles/` contains 5 PNG files. `output/layers.json` has bounds metadata for each layer.

- [ ] **Step 3: Commit**

```bash
git add make_tiles.py
git commit -m "feat: add GeoTIFF to PNG tile converter for Leaflet overlays"
```

---

### Task 5: Point Data Export

**Files:**
- Create: `export_points.py` — exports airport/Costco CSVs to GeoJSON for Leaflet markers

- [ ] **Step 1: Write point exporter**

```python
"""Export airport and Costco point data as GeoJSON for Leaflet."""

import csv
import json
import os
import config


def csv_to_geojson(csv_path, output_path, properties_fields=None, min_enplanements=None):
    """Convert a CSV with lat/lon columns to a GeoJSON FeatureCollection."""
    features = []
    with open(csv_path, 'r') as f:
        reader = csv.DictReader(f)
        for row in reader:
            if min_enplanements is not None and int(row['enplanements']) < min_enplanements:
                continue
            props = {}
            if properties_fields:
                for field in properties_fields:
                    if field in row:
                        props[field] = row[field]
            feature = {
                'type': 'Feature',
                'geometry': {
                    'type': 'Point',
                    'coordinates': [float(row['lon']), float(row['lat'])],
                },
                'properties': props,
            }
            features.append(feature)

    geojson = {'type': 'FeatureCollection', 'features': features}
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, 'w') as f:
        json.dump(geojson, f)
    print(f"  Exported {len(features)} features to {output_path}")


def export_all_points():
    """Export airport and Costco points as GeoJSON."""
    print("Exporting point data...")
    csv_to_geojson(
        'data/airports.csv', 'output/airports.geojson',
        properties_fields=['iata', 'name', 'city', 'state', 'enplanements'],
        min_enplanements=config.AIRPORT_MIN_ENPLANEMENTS,
    )
    csv_to_geojson(
        'data/costco.csv', 'output/costcos.geojson',
        properties_fields=['city', 'state'],
    )


if __name__ == '__main__':
    export_all_points()
```

- [ ] **Step 2: Test point export**

Run: `python export_points.py`

Expected: `output/airports.geojson` (55 features), `output/costcos.geojson` (~236 features).

- [ ] **Step 3: Commit**

```bash
git add export_points.py
git commit -m "feat: add CSV to GeoJSON point exporter for Leaflet markers"
```

---

### Task 6: Main Process Script

**Files:**
- Create: `process.py` — orchestrates everything

- [ ] **Step 1: Write `process.py`**

```python
"""Main processing script — runs GEE processing, tile generation, and point export."""

import sys
from gee_layers import process_all as gee_process
from make_tiles import generate_all_tiles
from export_points import export_all_points


def main():
    print("=" * 60)
    print("Western US House-Hunting GIS Pipeline")
    print("=" * 60)
    print()

    # Phase 1: GEE cloud processing + download
    gee_process()
    print()

    # Phase 2: Convert GeoTIFFs to PNG overlays
    generate_all_tiles()
    print()

    # Phase 3: Export point data for markers
    export_all_points()
    print()

    print("=" * 60)
    print("Done! Open index.html in your browser to view the map.")
    print("=" * 60)


if __name__ == '__main__':
    main()
```

- [ ] **Step 2: Commit**

```bash
git add process.py
git commit -m "feat: add main process.py orchestrator"
```

---

## Chunk 4: Web Map & Integration

### Task 7: Leaflet Web Map

**Files:**
- Create: `index.html` — interactive map with toggleable layers

- [ ] **Step 1: Write `index.html`**

```html
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Western US House-Hunting Map</title>
    <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
    <style>
        body { margin: 0; padding: 0; }
        #map { width: 100vw; height: 100vh; }
        .info-panel {
            padding: 10px 14px;
            background: white;
            border-radius: 5px;
            box-shadow: 0 0 15px rgba(0,0,0,0.2);
            max-width: 300px;
            line-height: 1.5;
        }
        .info-panel h3 { margin: 0 0 8px; }
        .legend-color {
            display: inline-block;
            width: 14px;
            height: 14px;
            margin-right: 6px;
            vertical-align: middle;
            border: 1px solid #999;
        }
    </style>
</head>
<body>
    <div id="map"></div>
    <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
    <script>
        const map = L.map('map').setView([40.5, -114], 5);

        // Base layer
        L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
            attribution: '&copy; OpenStreetMap contributors',
            maxZoom: 18,
        }).addTo(map);

        // Load all data sources in parallel, build map when ready
        Promise.all([
            fetch('output/layers.json').then(r => r.json()),
            fetch('data/states.geojson').then(r => r.json()),
            fetch('output/airports.geojson').then(r => r.json()),
            fetch('output/costcos.geojson').then(r => r.json()),
        ])
        .then(([layersMeta, statesData, airportsData, costcosData]) => {
            const overlays = {};

            // Raster overlay layers
            const layerLabels = {
                dust_mite: 'Dust Mite Hostile Zone',
                summer_heat: 'Cool Summers (<85\u00b0F)',
                airport_buffer: 'Near Airport (100 mi)',
                costco_buffer: 'Near Costco (75 mi)',
                candidate: 'Candidate Zones (all criteria)',
            };
            for (const [name, meta] of Object.entries(layersMeta)) {
                const overlay = L.imageOverlay(
                    meta.file,
                    meta.bounds,
                    { opacity: 0.7, interactive: false }
                );
                overlays[layerLabels[name] || name] = overlay;
                if (name === 'candidate') overlay.addTo(map);
            }

            // State boundaries
            overlays['State Boundaries'] = L.geoJSON(statesData, {
                style: { color: '#666', weight: 1.5, fillOpacity: 0 },
            }).addTo(map);

            // Airport markers
            overlays['Airports'] = L.geoJSON(airportsData, {
                pointToLayer: (feature, latlng) =>
                    L.circleMarker(latlng, {
                        radius: 5, fillColor: '#1E90FF',
                        color: '#fff', weight: 1, fillOpacity: 0.8,
                    }),
                onEachFeature: (feature, layer) => {
                    const p = feature.properties;
                    layer.bindPopup(
                        `<b>${p.iata}</b> \u2014 ${p.name}<br>` +
                        `${p.city}, ${p.state}<br>` +
                        `${Number(p.enplanements).toLocaleString()} annual passengers`
                    );
                },
            });

            // Costco markers
            overlays['Costco Locations'] = L.geoJSON(costcosData, {
                pointToLayer: (feature, latlng) =>
                    L.circleMarker(latlng, {
                        radius: 3, fillColor: '#FF1493',
                        color: '#fff', weight: 1, fillOpacity: 0.8,
                    }),
                onEachFeature: (feature, layer) => {
                    const p = feature.properties;
                    layer.bindPopup(`<b>Costco</b><br>${p.city}, ${p.state}`);
                },
            });

            // Layer control
            L.control.layers(null, overlays, {
                collapsed: false, position: 'topright',
            }).addTo(map);
        })
        .catch(err => {
            console.error('Failed to load map data:', err);
            document.getElementById('map').innerHTML =
                '<div style="padding:2em;text-align:center">' +
                '<h2>Map data not found</h2>' +
                '<p>Run <code>python process.py</code> first, then serve with ' +
                '<code>python -m http.server 8000</code></p></div>';
        });

        // Legend
        const legend = L.control({ position: 'bottomright' });
        legend.onAdd = function () {
            const div = L.DomUtil.create('div', 'info-panel');
            div.innerHTML = `
                <h3>Legend</h3>
                <div><span class="legend-color" style="background:rgba(0,200,0,0.6)"></span> Candidate Zones</div>
                <div><span class="legend-color" style="background:rgba(138,43,226,0.5)"></span> Dust Mite Hostile</div>
                <div><span class="legend-color" style="background:rgba(255,140,0,0.5)"></span> Cool Summers</div>
                <div><span class="legend-color" style="background:rgba(30,144,255,0.4)"></span> Near Airport</div>
                <div><span class="legend-color" style="background:rgba(255,20,147,0.4)"></span> Near Costco</div>
            `;
            return div;
        };
        legend.addTo(map);
    </script>
</body>
</html>
```

- [ ] **Step 2: Commit**

```bash
git add index.html
git commit -m "feat: add Leaflet web map with toggleable layer overlays"
```

---

### Task 8: End-to-End Verification

- [ ] **Step 1: Install dependencies**

Run: `pip install -r requirements.txt`

- [ ] **Step 2: Run full pipeline**

Run: `python process.py`

Verify:
- GEE authenticates successfully
- 5 GeoTIFF files appear in `output/`
- 5 PNG files appear in `output/tiles/`
- `output/layers.json` exists with bounds metadata
- `output/airports.geojson` and `output/costcos.geojson` exist

- [ ] **Step 3: Serve and test web map**

Leaflet image overlays require a local HTTP server (file:// protocol blocks fetch). Run:

```bash
python -m http.server 8000
```

Open `http://localhost:8000` in browser. Verify:
- Map loads centered on western US
- Candidate zones (green) are visible
- Layer control panel shows all layers
- Toggling layers on/off works
- Clicking airport markers shows popup with name and enplanements
- Clicking Costco markers shows popup with city/state
- State boundaries render as light gray outlines

- [ ] **Step 4: Commit any fixes**

```bash
git add -A
git commit -m "fix: address issues found during end-to-end testing"
```

- [ ] **Step 5: Add README.md**

Create a README with:
- What this project does (1-2 sentences)
- Prerequisites (Python 3.9+, GEE account)
- Setup steps (`pip install`, `earthengine authenticate`, `python process.py`, `python -m http.server`)
- How to adjust thresholds (edit `config.py`)
- Screenshot placeholder

```bash
git add README.md
git commit -m "docs: add README with setup instructions"
```
