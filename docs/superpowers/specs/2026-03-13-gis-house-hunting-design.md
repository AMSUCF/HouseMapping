# GIS House-Hunting Visualization — Western US

## Purpose

A Python-automated GIS pipeline that identifies candidate areas in the western US meeting four livability criteria simultaneously. The output is a styled QGIS project file (.qgz) with all data layers and an overlap "candidate zones" layer highlighted. Designed for a user new to GIS — one command runs the full pipeline.

## Scope

**11 Western US States:** WA, OR, CA, ID, MT, WY, NV, UT, CO, AZ, NM

**Criteria:**

| Criterion | Proxy/Metric | Threshold |
|---|---|---|
| Dust mite absence | Combination of low humidity + high elevation | Mean annual RH < 50% AND elevation >= 5,000 ft |
| Major airport proximity | Drive time to airports with >= 100k annual enplanements | Within 2-hour drive |
| Costco proximity | Drive time to nearest Costco warehouse | Within 1.5-hour drive |
| Mild summers | Average daily high temperature in July + August | < 85°F |

## Architecture

Three-phase Python pipeline:

### Phase 1: Cloud Processing (Google Earth Engine)

Queries GEE for raster data, applies thresholds in the cloud, downloads only the binary pass/fail layers as GeoTIFFs.

- **Elevation:** USGS/SRTMGL1_003 (30m SRTM), resampled to 4km. Threshold: >= 5,000 ft.
- **Humidity:** PRISM mean relative humidity normals (4km). Threshold: annual mean < 50%.
- **Dust Mite Hostility:** Logical AND of elevation + humidity layers.
- **Summer Heat:** PRISM tmax normals (4km). Average of July + August monthly normals. Threshold: < 85°F.

All layers clipped to the 11-state boundary before download. Output resolution: 4km (matching PRISM, the coarsest input).

### Phase 2: Local Processing

- **Airports:** Bundled CSV with FAA airport coordinates and enplanement data, filtered to >= 100,000 annual enplanements (~25-35 airports in scope).
- **Costco:** Bundled CSV with warehouse lat/lon coordinates (~30 locations in the western states).
- **Isochrones:** OpenRouteService API generates drive-time polygons. 2-hour isochrones for airports, 1.5-hour for Costcos. Results cached as GeoJSON files to avoid re-fetching on subsequent runs.

### Phase 3: Assembly

- Converts all raster criteria to vector polygons.
- Intersects all layers (dust mite hostility, summer heat, airport isochrone union, Costco isochrone union) to produce a "candidate zones" polygon layer.
- Generates a styled QGIS project file (.qgz) with all layers loaded.

## Data Sources

| Data | Source | Format | Resolution | Access |
|---|---|---|---|---|
| Elevation | GEE: USGS/SRTMGL1_003 | Raster (GeoTIFF) | 30m (resampled to 4km) | GEE API (free account) |
| Humidity | GEE: PRISM normals | Raster (GeoTIFF) | 4km | GEE API (free account) |
| Temperature | GEE: PRISM tmax normals | Raster (GeoTIFF) | 4km | GEE API (free account) |
| State boundaries | Bundled GeoJSON (Census TIGER/Line) | Vector | N/A | Bundled in repo |
| Airports | Bundled CSV (FAA data) | Point | N/A | Bundled in repo |
| Costco locations | Bundled CSV | Point | N/A | Bundled in repo |
| Drive-time isochrones | OpenRouteService API | Vector (GeoJSON) | N/A | Free API key |

## Project Structure

```
HouseMapping/
├── run.py                  # Main entry point
├── requirements.txt        # Python dependencies
├── README.md               # Setup instructions
├── config.py               # Configurable thresholds and settings
├── src/
│   ├── gee_processing.py   # GEE queries: elevation, humidity, temperature
│   ├── isochrones.py       # OpenRouteService isochrone generation + caching
│   ├── assembly.py         # Layer intersection, candidate zone computation
│   └── qgis_project.py    # Generates styled .qgz project file
├── data/
│   ├── airports.csv        # FAA airports with coords + enplanements
│   ├── costco.csv          # Costco locations with lat/lon
│   └── states.geojson      # Western US state boundaries
└── output/                 # Generated files (gitignored)
    ├── *.tif               # Downloaded GEE rasters
    ├── isochrones/         # Cached isochrone GeoJSONs
    └── western_us.qgz      # Final QGIS project file
```

## Configuration

All thresholds are centralized in `config.py`:

```python
ELEVATION_MIN_FT = 5000
HUMIDITY_MAX_PCT = 50
SUMMER_TMAX_MAX_F = 85
AIRPORT_DRIVE_MINUTES = 120
COSTCO_DRIVE_MINUTES = 90
AIRPORT_MIN_ENPLANEMENTS = 100000

WESTERN_STATES = ["WA", "OR", "CA", "ID", "MT", "WY", "NV", "UT", "CO", "AZ", "NM"]
```

## QGIS Project Styling

- State boundaries: light gray base layer
- Each criteria layer: semi-transparent color overlay (toggleable)
- Candidate zones (intersection of all criteria): bold green highlight
- Airport and Costco points: labeled markers
- Isochrone rings: dashed outlines

## Dependencies

**Prerequisites:**
1. Python 3.9+
2. Free Google Earth Engine account — one-time `earthengine authenticate`
3. Free OpenRouteService API key (set as environment variable `ORS_API_KEY`)

**Python packages:**
- `earthengine-api` — GEE cloud processing
- `geemap` — GEE export helpers
- `geopandas` — vector processing
- `shapely` — geometry operations
- `rasterio` — raster I/O
- `openrouteservice` — isochrone API client
- `requests` — HTTP

**QGIS project file** is generated as XML (zipped into .qgz) — no QGIS Python bindings required at build time. User opens the output in QGIS Desktop.

## Runtime

- GEE processing + download: ~2-5 minutes
- Isochrone generation: ~5-10 minutes (ORS free tier: 20 req/min, ~65 locations)
- Assembly + project generation: < 1 minute
- **Total first run: ~10-15 minutes.** Subsequent runs with cached isochrones: ~3-5 minutes.

## Usage

```bash
pip install -r requirements.txt
earthengine authenticate
export ORS_API_KEY=your_key_here
python run.py
# Open output/western_us.qgz in QGIS Desktop
```
