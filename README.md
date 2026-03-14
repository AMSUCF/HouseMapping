# Western US House-Hunting Map

Interactive web map that identifies candidate areas in the western US (WA, OR, CA, ID, MT, WY, NV, UT, CO, AZ, NM) where four livability criteria overlap:

- **Low dust mites** — high elevation (>5,000 ft) AND low humidity (RH <50% year-round)
- **Cool summers** — average July/August high temperature below 85F
- **Near a major airport** — within ~100 miles of an airport with 100k+ annual passengers
- **Near a Costco** — within ~75 miles of a Costco warehouse

## Prerequisites

- Python 3.9+
- [Google Earth Engine account](https://earthengine.google.com/) (free)
- [QGIS](https://qgis.org/) (optional, for viewing output GeoTIFFs directly)

## Setup

```bash
pip install -r requirements.txt
earthengine authenticate
```

## Usage

```bash
python process.py
python -m http.server 8000
```

Open http://localhost:8000 in your browser. Toggle layers on/off using the control panel in the top-right corner.

## How It Works

1. **`process.py`** orchestrates three phases:
   - **GEE Processing** (`gee_layers.py`) — queries Google Earth Engine for elevation, humidity, and temperature data. Applies thresholds in the cloud and downloads small binary GeoTIFFs (~1-2 MB each).
   - **Tile Generation** (`make_tiles.py`) — converts GeoTIFFs to colored PNG image overlays for Leaflet.
   - **Point Export** (`export_points.py`) — converts airport/Costco CSVs to GeoJSON for map markers.

2. **`index.html`** — Leaflet web map that loads all layers with a toggle control panel.

## Configuration

Edit `config.py` to adjust thresholds:

```python
ELEVATION_MIN_FT = 5000      # minimum elevation for dust mite criterion
HUMIDITY_MAX_PCT = 50         # maximum relative humidity (%)
SUMMER_TMAX_MAX_F = 85        # maximum avg July/Aug high temp (F)
AIRPORT_RADIUS_MI = 100       # straight-line radius for airport proximity
COSTCO_RADIUS_MI = 75         # straight-line radius for Costco proximity
AIRPORT_MIN_ENPLANEMENTS = 100000  # minimum annual passengers
```

## Data Sources

- Elevation: [USGS SRTM](https://developers.google.com/earth-engine/datasets/catalog/USGS_SRTMGL1_003) (30m, via GEE)
- Climate: [PRISM 30-year normals](https://developers.google.com/earth-engine/datasets/catalog/OREGONSTATE_PRISM_Norm91m) (via GEE)
- Airports: FAA CY2024 enplanement data
- Costco locations: compiled from public store locator
- State boundaries: Census TIGER/Line
