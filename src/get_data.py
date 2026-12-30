"""Step 1. Fetch the open data and keep only the parts we need.

    python -m src.get_data            download (needs git) and clean
    python -m src.get_data --from X   use copies that are already in folder X

Every source is pinned to one exact version (commit), so a re-run gives the same data.
"""
import argparse
import io
import json
import pickle
import shutil
import subprocess

from .config import RAW

SOURCES = {
    "osm_2019": {"url": "https://github.com/codefeeder/POI", "commit": "4f15dd7380b76b7aacf32b10b00c9366f7f41484",
                 "what": "All tagged OpenStreetMap points in Delhi, 6 Nov 2019", "licence": "ODbL 1.0",
                 "credit": "(c) OpenStreetMap contributors"},
    "city_2026": {"url": "https://github.com/rohilla-aditya/isometric-delhi", "commit": "9e00e55d63a69c788959ed2d2b3901b4445c9c5e",
                  "what": "Roads, land use, water, metro lines and buildings with heights, Nov 2026",
                  "licence": "ODbL 1.0; building heights partly CC BY 4.0",
                  "credit": "(c) OpenStreetMap contributors, Overture Maps, Google Open Buildings 2.5D"},
    "delhi_boundary": {"url": "https://github.com/datameet/Municipal_Spatial_Data", "commit": "9b4d1c2ece54cdeb6f5e8bad9ccad7844f783b17",
                       "what": "Delhi boundary", "licence": "CC BY-SA 2.5 India", "credit": "DataMeet"},
}
FOLDERS = {"osm_2019": "codefeeder_POI", "city_2026": "rohilla-aditya_isometric-delhi",
           "delhi_boundary": "datameet_Municipal_Spatial_Data"}

# Only these tags are kept. Anything about a person (owner, operator, phone, image...) is dropped here.
KEEP_TAGS = {"name", "shop", "amenity", "office", "leisure", "railway", "station", "highway", "place", "tourism",
             "healthcare", "brand", "natural", "barrier", "public_transport", "disused:shop", "disused:amenity"}


class PlainUnpickler(pickle.Unpickler):
    """A pickle file can run code when opened. This reader refuses everything except plain data."""

    def find_class(self, module, name):
        raise pickle.UnpicklingError(f"refused {module}.{name}: only plain data is allowed")


def clean_points(points):
    """Keep id, position and the allowed tags. Drop street vendors: one NGO import with people's names."""
    kept = []
    for p in points:
        tags = {k: v for k, v in p.get("tags", {}).items() if k in KEEP_TAGS}
        if tags.get("shop") == "street_vendor" or not tags:
            continue
        kept.append({"id": f"{p.get('type', 'node')}/{p['id']}", "lat": p["lat"], "lon": p["lon"], "tags": tags})
    return kept


def clone(key, folder):
    source = SOURCES[key]
    target = folder / FOLDERS[key]
    if not target.exists():
        subprocess.run(["git", "clone", "-q", source["url"], str(target)], check=True)
        subprocess.run(["git", "-C", str(target), "checkout", "-q", source["commit"]], check=True)
    return target


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--from", dest="folder", default=None)
    args = parser.parse_args()
    RAW.mkdir(parents=True, exist_ok=True)
    from pathlib import Path
    folder = Path(args.folder) if args.folder else RAW / "sources"
    folder.mkdir(parents=True, exist_ok=True)

    osm = clone("osm_2019", folder)
    points = PlainUnpickler(io.BytesIO((osm / "nodes_list.pickle").read_bytes())).load()
    cleaned = clean_points(points)
    out = {"date": "2019-11-06", "source": "osm_2019", "points": cleaned}
    (RAW / "points_2019.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(f"points: {len(points)} read, {len(cleaned)} kept")

    city = clone("city_2026", folder)
    shutil.copytree(city / "public" / "data" / "cells", RAW / "city_cells", dirs_exist_ok=True)
    boundary = clone("delhi_boundary", folder)
    shutil.copy(boundary / "Delhi" / "Delhi_Boundary.geojson", RAW / "delhi_boundary.geojson")
    print("city map and boundary copied")


if __name__ == "__main__":
    main()
