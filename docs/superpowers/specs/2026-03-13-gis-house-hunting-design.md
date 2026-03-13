# GIS House-Hunting Visualization — Western US

## Purpose

A web-based interactive map that identifies candidate areas in the western US meeting four livability criteria simultaneously. Users can toggle data layers on/off and see the overlap "candidate zones" highlighted. A Python script processes the data via Google Earth Engine, then the user opens an HTML file in their browser.

## Scope

**11 Western US States:** WA, OR, CA, ID, MT, WY, NV, UT, CO, AZ, NM

**Criteria:**

| Criterion | Proxy/Metric | Threshold |
|---|---|---|
| Dust mite absence | Combination of low humidity + high elevation | Derived RH < 50% AND elevation >= 5,000 ft |
| Major airport proximity | Straight-line radius (~100 mi) as estimate for 2-hour drive | Within ~100 mi of airport with >= 100k annual enplanements (FAA CY2024) |
| Costco proximity | Straight-line radius (~75 mi) as estimate for 1.5-hour drive | Within ~75 mi of Costco warehouse |
| Mild summers | Average daily high temperature in July + August | < 85°F |

**Dust mite rationale:** Dust mites require sustained relative humidity above 50% to survive and reproduce. Populations decline significantly above 5,000 ft elevation due to low ambient humidity. The AND of both conditions identifies the most hostile environments for dust mites.

**Distance estimate rationale:** Straight-line radius is less accurate in mountainous terrain but eliminates the need for routing APIs and complex infrastructure. At regional scale for identifying candidate areas, this is sufficient.

## Architecture

Two-phase pipeline:

### Phase 1: Data Processing (Python + Google Earth Engine)

Queries GEE for raster data, applies thresholds in the cloud, exports results.

**Raster layers (processed in GEE, exported as GeoTIFF):**

- **Elevation:** USGS/SRTMGL1_003 (30m SRTM), resampled to ~5km for manageable file size. Threshold: >= 5,000 ft.
- **Humidity (derived):** PRISM monthly normals (`OREGONSTATE/PRISM/Norm91m`). RH is derived from dew point temperature (`tdmean`) and mean air temperature (`tmean`) using the Magnus formula: `RH = 100 * exp((17.625 * Td) / (243.04 + Td)) / exp((17.625 * T) / (243.04 + T))`. PRISM temperatures are in Celsius. Computed per-month, then the maximum monthly RH across all 12 months is used (conservative: a location must be dry year-round). Threshold: max monthly derived RH < 50%.
- **Dust Mite Hostility:** Logical AND of elevation + humidity layers.
- **Summer Heat:** PRISM tmax normals (~928m, resampled to ~5km). Monthly normals for July (month=7) and August (month=8) are averaged. Threshold: < 85°F.
- **Candidate Zones:** Logical AND of dust mite hostility, summer heat, airport proximity, and Costco proximity.

RH values are clamped to [0, 100] and nodata pixels are masked.

All raster layers are clipped to the 11-state boundary (using GEE's built-in `TIGER/2018/States` for clipping) and exported at ~5km resolution. At this resolution, each binary GeoTIFF for the western US is roughly 1-2 MB.

**Vector layers (generated locally in Python):**

- **Airport buffers:** Bundled CSV → geodesic buffer circles at 100 mi radius → union → GeoJSON. Small file (~50 KB).
- **Costco buffers:** Bundled CSV → geodesic buffer circles at 75 mi radius → union → GeoJSON. Small file (~200 KB).
- **Airport/Costco points:** Exported as GeoJSON for marker display.

**Export mechanism:** `ee.batch.Export.image.toDrive()` exports GeoTIFFs to the user's Google Drive. The script then converts GeoTIFFs to PNG tile overlays (using `rasterio` + simple color mapping) for Leaflet consumption. This avoids the GeoJSON file size problem entirely — raster-derived layers stay as rasters.

### Phase 2: Web Visualization (Leaflet)

A single-page HTML app using Leaflet.js:

- OpenStreetMap tile base layer
- Raster criteria layers rendered as **image overlays** (colored PNGs with transparency), toggleable via layer control
- Airport and Costco buffer polygons rendered as GeoJSON overlays
- Airport and Costco points shown as labeled markers
- Candidate zones shown as a bold green image overlay
- Layer control panel to toggle each layer independently

## Data Sources

| Data | Source | Access |
|---|---|---|
| Elevation | GEE: USGS/SRTMGL1_003 | GEE API (free account) |
| Humidity (derived) | GEE: OREGONSTATE/PRISM/Norm91m (tdmean + tmean, all 12 months) | GEE API (free account) |
| Temperature | GEE: OREGONSTATE/PRISM/Norm91m (tmax, months 7-8) | GEE API (free account) |
| State clipping boundary | GEE: TIGER/2018/States (used in-cloud, not downloaded) | GEE built-in |
| State display boundary | Bundled GeoJSON (Census TIGER/Line 2024) | Bundled in repo |
| Airports | Bundled CSV (FAA CY2024 enplanement data with lat/lon) | Bundled in repo |
| Costco locations | Bundled CSV (compiled from public store locator, ~200+ western US locations) | Bundled in repo |

## Project Structure

```
HouseMapping/
├── process.py              # Runs GEE queries, downloads from Drive, generates tiles
├── requirements.txt        # Python dependencies
├── README.md               # Setup instructions
├── config.py               # Configurable thresholds and settings
├── data/
│   ├── airports.csv        # FAA airports with coords + enplanements
│   ├── costco.csv          # Costco locations with lat/lon
│   └── states.geojson      # Western US state boundaries (display)
├── output/                 # Generated files (gitignored)
│   ├── tiles/              # PNG image overlays for each raster layer
│   ├── airport_buffers.geojson
│   ├── costco_buffers.geojson
│   ├── airports.geojson
│   └── costcos.geojson
└── index.html              # Leaflet web map — open in browser
```

## Configuration

All thresholds are centralized in `config.py`:

```python
ELEVATION_MIN_FT = 5000
HUMIDITY_MAX_PCT = 50
SUMMER_TMAX_MAX_F = 85
AIRPORT_RADIUS_MI = 100
COSTCO_RADIUS_MI = 75
AIRPORT_MIN_ENPLANEMENTS = 100000

WESTERN_STATES = ["WA", "OR", "CA", "ID", "MT", "WY", "NV", "UT", "CO", "AZ", "NM"]
```

## Dependencies

**Prerequisites:**
1. Python 3.9+
2. Free Google Earth Engine account — one-time `earthengine authenticate`
3. Google Drive access (GEE exports land in Drive, script downloads them)

**Python packages:**
- `earthengine-api` — GEE cloud processing and export
- `geopandas` — buffer generation for airport/Costco points
- `shapely` — geodesic buffer geometry
- `rasterio` — GeoTIFF to PNG conversion
- `Pillow` — PNG image generation
- `numpy` — array math for raster color mapping

**No routing APIs, no API keys beyond GEE.**

## Runtime

- GEE processing + export to Drive: ~3-5 minutes
- Download from Drive + tile generation: ~1-2 minutes
- **Total: ~5-7 minutes.** Mostly waiting on GEE export.

## Error Handling

- If GEE authentication fails, the script prints clear instructions to run `earthengine authenticate`.
- GEE exports are polled until complete, with a timeout and clear error message if they fail.
- Each layer is processed independently — a failure in one layer doesn't block the others.
- The script can be re-run; it skips layers whose output files already exist (use `--force` to regenerate).

## Usage

```bash
pip install -r requirements.txt
earthengine authenticate
python process.py
# Open index.html in your browser
```
