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

# Google Earth Engine project ID
# Set this to your GCP project ID after creating one.
# If empty, the script will prompt you.
GEE_PROJECT = ''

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
