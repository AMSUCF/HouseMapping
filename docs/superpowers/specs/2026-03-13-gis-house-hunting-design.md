# GIS House-Hunting Visualization — Western US

## Purpose

A Python-automated GIS pipeline that identifies candidate areas in the western US meeting four livability criteria simultaneously. The output is a styled QGIS project file (.qgz) with all data layers and an overlap "candidate zones" layer highlighted. Designed for a user new to GIS — one command runs the full pipeline.

## Scope

**11 Western US States:** WA, OR, CA, ID, MT, WY, NV, UT, CO, AZ, NM

**Criteria:**

| Criterion | Proxy/Metric | Threshold |
|---|---|---|
| Dust mite absence | Combination of low humidity + high elevation | Derived RH < 50% AND elevation >= 5,000 ft |
| Major airport proximity | Drive time to airports with >= 100k annual enplanements (FAA CY2024) | Within 2-hour drive |
| Costco proximity | Drive time to nearest Costco warehouse | Within 1.5-hour drive |
| Mild summers | Average daily high temperature in July + August | < 85F |

**Dust mite rationale:** Dust mites require sustained relative humidity above 50% to survive and reproduce. Populations decline significantly above 5,000 ft elevation due to low ambient humidity. The AND of both conditions identifies the most hostile environments for dust mites.

## Architecture

Three-phase Python pipeline:

### Phase 1: Cloud Processing (Google Earth Engine)

Queries GEE for raster data, applies thresholds in the cloud, downloads only the binary pass/fail layers as GeoTIFFs.

- **Elevation:** USGS/SRTMGL1_003 (30m SRTM), resampled to ~928m to match PRISM. Threshold: >= 5,000 ft.
- **Humidity (derived):** PRISM normals (`OREGONSTATE/PRISM/Norm91m`) do not include a relative humidity band directly. RH is derived from dew point temperature (`tdmean`) and mean air temperature (`tmean`) using the Magnus formula: `RH = 100 * exp((17.625 * Td) / (243.04 + Td)) / exp((17.625 * T) / (243.04 + T))`. This computation runs within GEE. Threshold: annual mean derived RH < 50%.
- **Dust Mite Hostility:** Logical AND of elevation + humidity layers.
- **Summer Heat:** PRISM tmax normals (~928m). Average of July + August monthly normals. Threshold: < 85F.

RH values are clamped to [0, 100] and nodata pixels are masked to handle sparse station coverage at high elevations.

All layers clipped to the 11-state boundary before download. Output resolution: ~928m (native PRISM 30-arcsecond pixel scale from `OREGONSTATE/PRISM/Norm91m`, commonly referred to as "800m").

**Target CRS:** EPSG:5070 (NAD83/Conus Albers Equal Area) for accurate area calculations.

### Phase 2: Local Processing

- **Airports:** Bundled CSV with FAA airport coordinates and enplanement data (CY2024), filtered to >= 100,000 annual enplanements (~25-35 airports in scope).
- **Costco:** Bundled CSV with warehouse lat/lon coordinates (~200+ locations in the western states).
- **Isochrones:** Valhalla routing engine generates drive-time polygons. 2-hour isochrones for airports, 1.5-hour for Costcos. The public Valhalla server (valhalla1.openstreetmap.de) supports drive times up to its configured max (default 120 min). Results cached as GeoJSON files to avoid re-fetching on subsequent runs.
- **Startup validation:** Before batch processing, a single test isochrone request (120 min) verifies the server accepts the required time range. If it fails, the pipeline exits with instructions to self-host Valhalla via Docker.
- **Rate limiting:** Requests to the public Valhalla server are paced at ~1 req/sec to respect fair-use policy. With ~230+ locations total, isochrone generation takes ~4-5 minutes. For repeated runs or heavy use, self-hosting Valhalla via Docker with a western-US OSM extract is recommended.
- **Partial failure handling:** Each isochrone is cached individually. If the pipeline is interrupted, a re-run skips already-cached locations and resumes from where it left off.

### Phase 3: Assembly

- All analysis stays in **raster space** to avoid expensive vector conversions. Isochrone polygons are rasterized to the same ~928m grid as the GEE layers.
- Binary raster overlay (logical AND across all layers) produces the "candidate zones" raster.
- The candidate zones raster is vectorized once (with simplification tolerance) for the highlight layer.
- Generates a styled QGIS project file (.qgz) with all layers loaded.

## Data Sources

| Data | Source | Format | Resolution | Access |
|---|---|---|---|---|
| Elevation | GEE: USGS/SRTMGL1_003 | Raster (GeoTIFF) | 30m (resampled to ~928m) | GEE API (free account) |
| Humidity (derived) | GEE: OREGONSTATE/PRISM/Norm91m (tdmean + tmean) | Raster (GeoTIFF) | ~928m | GEE API (free account) |
| Temperature | GEE: OREGONSTATE/PRISM/Norm91m (tmax) | Raster (GeoTIFF) | ~928m | GEE API (free account) |
| State boundaries | Bundled GeoJSON (Census TIGER/Line) | Vector | N/A | Bundled in repo |
| Airports | Bundled CSV (FAA CY2024 enplanement data) | Point | N/A | Bundled in repo |
| Costco locations | Bundled CSV | Point | N/A | Bundled in repo |
| Drive-time isochrones | Valhalla public server | Vector (GeoJSON) | N/A | No API key needed |

## Project Structure

```
HouseMapping/
├── run.py                  # Main entry point
├── requirements.txt        # Python dependencies
├── README.md               # Setup instructions
├── config.py               # Configurable thresholds and settings
├── src/
│   ├── gee_processing.py   # GEE queries: elevation, humidity, temperature
│   ├── isochrones.py       # Valhalla isochrone generation + caching
│   ├── assembly.py         # Raster overlay, candidate zone computation
│   └── qgis_project.py    # Generates styled .qgz project file via PyQGIS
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

A sidecar `output/run_metadata.json` is written alongside the QGIS project recording the config thresholds, data source versions, and run timestamp for reproducibility.

## QGIS Project Styling

Generated using PyQGIS bindings (via `qgis.core` API) for reliable, version-safe project creation.

- State boundaries: light gray base layer
- Each criteria layer: semi-transparent color overlay (toggleable)
- Candidate zones (intersection of all criteria): bold green highlight
- Airport and Costco points: labeled markers
- Isochrone rings: dashed outlines

## Dependencies

**Prerequisites:**
1. Python 3.9+
2. QGIS 3.x installed (provides PyQGIS bindings used for project file generation)
3. Free Google Earth Engine account — one-time `earthengine authenticate`

**Python packages:**
- `earthengine-api` — GEE cloud processing
- `geopandas` — vector processing
- `shapely` — geometry operations
- `rasterio` — raster I/O
- `requests` — HTTP (for Valhalla API calls)
- `numpy` — raster math

No API keys needed for isochrones (Valhalla public server).

## Runtime

- GEE processing + download: ~2-5 minutes
- Isochrone generation: ~4-5 minutes (~230+ locations at ~1 req/sec, cached after first run)
- Assembly + project generation: < 1 minute
- **Total first run: ~8-12 minutes.** Subsequent runs with cached isochrones: ~3-5 minutes.

## Error Handling

- Each pipeline phase can be re-run independently. Phase 2 skips cached isochrones. Phase 3 works from whatever outputs exist.
- If GEE authentication expires mid-run, the user is prompted to re-authenticate and the GEE phase restarts.
- Network failures during isochrone generation are retried 3 times with backoff before skipping and logging the failed location.

## Usage

```bash
pip install -r requirements.txt
earthengine authenticate
python run.py
# Open output/western_us.qgz in QGIS Desktop
```
