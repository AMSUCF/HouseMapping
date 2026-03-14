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
