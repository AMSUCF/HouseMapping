"""Main processing script — runs GEE processing, tile generation, and point export."""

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
