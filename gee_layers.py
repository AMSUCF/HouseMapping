"""Google Earth Engine processing — compute all raster layers in the cloud."""

import csv
import os
import sys
import requests
import ee
import config


def authenticate():
    """Authenticate and initialize GEE. Prompts user if needed."""
    project = config.GEE_PROJECT

    if not project:
        print()
        print("=" * 60)
        print("Google Earth Engine requires a Google Cloud project.")
        print()
        print("If you don't have one yet:")
        print("  1. Go to https://console.cloud.google.com/projectcreate")
        print("  2. Create a project (any name, e.g. 'house-mapping')")
        print("  3. Go to https://console.cloud.google.com/apis/library/earthengine.googleapis.com")
        print("  4. Click 'Enable' to activate the Earth Engine API")
        print("  5. Register for Earth Engine at https://signup.earthengine.google.com")
        print("=" * 60)
        print()
        project = input("Enter your Google Cloud project ID: ").strip()
        if not project:
            print("Error: A project ID is required.")
            sys.exit(1)
        # Save it to config for future runs
        _save_project_to_config(project)

    try:
        ee.Initialize(project=project)
    except Exception:
        print("GEE authentication required. A browser window will open.")
        ee.Authenticate()
        ee.Initialize(project=project)
    print(f"GEE authenticated successfully (project: {project}).")


def _save_project_to_config(project):
    """Write the project ID back to config.py so the user doesn't have to enter it again."""
    config_path = os.path.join(os.path.dirname(__file__), 'config.py')
    with open(config_path, 'r') as f:
        content = f.read()
    content = content.replace("GEE_PROJECT = ''", f"GEE_PROJECT = '{project}'")
    with open(config_path, 'w') as f:
        f.write(content)
    config.GEE_PROJECT = project
    print(f"Saved project ID '{project}' to config.py.")


def get_western_us_region():
    """Return the western US geometry from TIGER/2018/States."""
    states = ee.FeatureCollection('TIGER/2018/States')
    western = states.filter(ee.Filter.inList('STATEFP', config.WESTERN_STATE_FIPS))
    return western.geometry()


def compute_elevation_layer(region):
    """Binary raster: 1 where elevation >= threshold, 0 elsewhere."""
    threshold_m = config.ELEVATION_MIN_FT * 0.3048  # feet to meters
    srtm = ee.Image('USGS/SRTMGL1_003').select('elevation')
    return srtm.gte(threshold_m).clip(region).rename('elevation_pass')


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


def compute_dust_mite_layer(elevation_pass, humidity_pass):
    """Binary raster: 1 where BOTH elevation and humidity criteria are met."""
    return elevation_pass.And(humidity_pass).rename('dust_mite_pass')


def compute_summer_heat_layer(region):
    """Binary raster: 1 where avg July+Aug tmax < threshold, 0 elsewhere."""
    prism = ee.ImageCollection('OREGONSTATE/PRISM/Norm91m')
    july = prism.filter(ee.Filter.calendarRange(7, 7, 'month')).first().select('tmax')
    august = prism.filter(ee.Filter.calendarRange(8, 8, 'month')).first().select('tmax')
    avg_tmax_c = july.add(august).divide(2)
    # Convert threshold from F to C: (F - 32) * 5/9
    threshold_c = (config.SUMMER_TMAX_MAX_F - 32) * 5.0 / 9.0
    return avg_tmax_c.lt(threshold_c).clip(region).rename('summer_heat_pass')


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
