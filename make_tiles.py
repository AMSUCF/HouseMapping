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
