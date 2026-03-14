# Western US House-Hunting Map

Interactive web map that identifies candidate areas in the western US where four livability criteria overlap:

- **Low dust mites** — high elevation (>5,000 ft) AND low humidity (RH <50% year-round)
- **Cool summers** — average July/August daily high below 85°F
- **Near a major airport** — within ~100 miles of an airport with 100k+ annual passengers
- **Near a Costco** — within ~75 miles of a Costco warehouse

The green "candidate zones" layer shows where **all four** criteria are satisfied simultaneously.
## States Covered

Arizona, California, Colorado, Idaho, Montana, Nevada, New Mexico, Oregon, Utah, Washington, Wyoming

---

## Prerequisites

| Requirement | Why |
|-------------|-----|
| **Python 3.9+** | Runs the data pipeline |
| **Google account** | Needed for Google Earth Engine (free) |
| **Internet connection** | GEE processing happens in the cloud; raster layers are downloaded (~5 MB total) |

You do **not** need QGIS, GDAL, or any desktop GIS software.

---

## Step-by-Step Setup

### 1. Clone the repo

```bash
git clone https://github.com/YOUR_USERNAME/HouseMapping.git
cd HouseMapping
```

### 2. Create a Python virtual environment (recommended)

```bash
python -m venv venv

# On macOS/Linux:
source venv/bin/activate

# On Windows (Command Prompt):
venv\Scripts\activate

# On Windows (PowerShell):
venv\Scripts\Activate.ps1
```

### 3. Install Python dependencies

```bash
pip install -r requirements.txt
```

This installs: `earthengine-api`, `rasterio`, `numpy`, `Pillow`, `requests`.

### 4. Set up Google Earth Engine (one-time)

Google Earth Engine (GEE) is a free cloud platform for geospatial analysis. You need a Google Cloud project with the Earth Engine API enabled.

**a) Create a Google Cloud project** (skip if you already have one):
1. Go to [Google Cloud Console — Create Project](https://console.cloud.google.com/projectcreate)
2. Name it anything you like (e.g. `house-mapping`)
3. Click **Create**

**b) Enable the Earth Engine API:**
1. Go to [Earth Engine API page](https://console.cloud.google.com/apis/library/earthengine.googleapis.com)
2. Make sure your new project is selected in the dropdown at the top
3. Click **Enable**

**c) Register for Earth Engine:**
1. Go to [Earth Engine signup](https://signup.earthengine.google.com)
2. Follow the prompts (approval is usually instant for personal/research use)

**d) Authenticate from your terminal:**
```bash
earthengine authenticate
```
This opens a browser window. Sign in with your Google account and grant access. A token is saved locally so you only need to do this once.

### 5. Run the pipeline

```bash
python process.py
```

On first run, it will ask for your **Google Cloud project ID** (the one from step 4a — you can find it in the [Cloud Console dashboard](https://console.cloud.google.com/home/dashboard)). It saves the ID to `config.py` so you won't be asked again.

The pipeline runs three phases:
1. **GEE cloud processing** — computes elevation, humidity, temperature, and proximity layers on Google's servers, then downloads binary GeoTIFFs (~1-2 MB each)
2. **Tile generation** — converts GeoTIFFs to colored PNG overlays for the web map
3. **Point export** — converts airport/Costco CSVs to GeoJSON for map markers

This takes roughly 2-5 minutes depending on your connection.

### 6. View the map

Start a local web server (needed because browsers block local file:// AJAX requests):

```bash
python -m http.server 8000
```

Open **http://localhost:8000** in your browser.

Use the **layer control panel** (top-right) to toggle layers on and off. Click airport or Costco markers for details.

---

## Customizing the Criteria

Edit `config.py` to change thresholds:

```python
ELEVATION_MIN_FT = 5000       # minimum elevation for dust mite criterion
HUMIDITY_MAX_PCT = 50          # maximum relative humidity (%)
SUMMER_TMAX_MAX_F = 85         # max average July/Aug daily high (°F)
AIRPORT_RADIUS_MI = 100        # straight-line miles from a major airport
COSTCO_RADIUS_MI = 75          # straight-line miles from a Costco
AIRPORT_MIN_ENPLANEMENTS = 100000  # minimum annual passengers for an airport to count
```

After editing, re-run `python process.py` (or `python process.py --force` to regenerate layers that already exist).

---

## Project Structure

```
HouseMapping/
├── config.py           # All tunable thresholds and settings
├── process.py          # Main entry point — runs all three phases
├── gee_layers.py       # Phase 1: GEE cloud processing + download
├── make_tiles.py       # Phase 2: GeoTIFF → PNG overlay conversion
├── export_points.py    # Phase 3: CSV → GeoJSON point export
├── index.html          # Leaflet web map (load in browser)
├── requirements.txt    # Python dependencies
├── data/
│   ├── airports.csv    # FAA airport data with enplanement counts
│   ├── costco.csv      # Costco warehouse locations
│   └── states.geojson  # Western US state boundaries
└── output/             # Generated at runtime (git-ignored)
    ├── *.tif           # Binary GeoTIFF layers from GEE
    ├── tiles/*.png     # Colored PNG overlays for Leaflet
    ├── layers.json     # Metadata (bounds) for each overlay
    ├── airports.geojson
    └── costcos.geojson
```

## How It Works

1. **GEE Processing** — Queries Google Earth Engine for USGS SRTM elevation data and PRISM 30-year climate normals. Applies thresholds server-side to produce small binary (0/1) rasters. Computes proximity buffers by creating point geometries from the CSV data, buffering them, and rasterizing. Downloads all layers as GeoTIFFs.

2. **Tile Generation** — Reads each GeoTIFF with `rasterio`, creates an RGBA image where pixels with value=1 get a semi-transparent color and value=0 pixels are fully transparent. Writes PNG files and a `layers.json` with geographic bounds.

3. **Web Map** — `index.html` uses Leaflet.js to display an OpenStreetMap basemap with image overlays positioned using the bounds from `layers.json`. The "Candidate Zones" layer (green) is shown by default. All layers are toggleable.

---

## Troubleshooting

| Problem | Solution |
|---------|----------|
| `earthengine authenticate` fails | Make sure you registered at [signup.earthengine.google.com](https://signup.earthengine.google.com) and enabled the API in Cloud Console |
| "No module named 'ee'" | Run `pip install earthengine-api` (or re-activate your venv) |
| "No module named 'rasterio'" | On Windows, try `pip install rasterio` — if it fails, install from [Christoph Gohlke's wheels](https://www.lfd.uci.edu/~gohlke/pythonlibs/#rasterio) or use `conda install rasterio` |
| Map shows "Map data not found" | You need to run `python process.py` first, then serve with `python -m http.server 8000` |
| Layers look blank/wrong | Try `python process.py --force` to regenerate all layers from scratch |
| GEE computation timeout | Rare at 5km resolution. If it happens, try again — GEE has intermittent load spikes |

---

## Data Sources

- **Elevation:** [USGS SRTM 30m](https://developers.google.com/earth-engine/datasets/catalog/USGS_SRTMGL1_003) (via GEE)
- **Climate:** [PRISM 30-year normals (1991–2020)](https://developers.google.com/earth-engine/datasets/catalog/OREGONSTATE_PRISM_Norm91m) (via GEE)
- **Airports:** FAA CY2024 enplanement statistics
- **Costco locations:** Compiled from public store locator data
- **State boundaries:** US Census TIGER/Line shapefiles

## License

MIT
