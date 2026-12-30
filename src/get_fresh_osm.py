"""Optional: download today's shops from OpenStreetMap. Run this on your own laptop (free, no account).

    python -m src.get_fresh_osm                      today's map  -> data/raw/points_fresh.json
    python -m src.get_fresh_osm --date 2023-01-01    the map as it was on that day -> data/raw/points_2023-01-01.json

Overpass is a free public server run by volunteers: this asks for Delhi in 4 parts, slowly, and says who we are.
After a fresh download, run:  python rebuild.py
"""
import argparse
import datetime
import json
import time

import httpx

from .config import RAW
from .get_data import clean_points

SERVER = "https://overpass-api.de/api/interpreter"
WHO = {"User-Agent": "location-model-student-project/2.0"}
SOUTH, WEST, NORTH, EAST = 28.40, 76.83, 28.89, 77.35
KEYS = '["shop"]', '["amenity"]', '["office"]', '["leisure"="fitness_centre"]', '["railway"="station"]', '["tourism"]', \
       '["highway"="bus_stop"]', '["highway"="crossing"]', '["highway"="traffic_signals"]', '["natural"="tree"]', '["barrier"]'


def query(box, date=None):
    b = ",".join(f"{v:.4f}" for v in box)
    when = f'[date:"{date}T00:00:00Z"]' if date else ""
    parts = "".join(f"node{k}({b});" for k in KEYS) + f'way["shop"]({b});way["amenity"]({b});node["place"]({b});'
    return f"[out:json][timeout:170]{when};({parts});out center tags;"


def to_point(e):
    """Buildings have a centre; points have their own position."""
    spot = e.get("center", e)
    return {"type": e["type"], "id": e["id"], "lat": spot.get("lat"), "lon": spot.get("lon"), "tags": e.get("tags", {})}


def download(date=None, send=httpx.post, pause=20):
    points = {}
    middle_lat, middle_lon = (SOUTH + NORTH) / 2, (WEST + EAST) / 2
    for box in ((SOUTH, WEST, middle_lat, middle_lon), (SOUTH, middle_lon, middle_lat, EAST),
                (middle_lat, WEST, NORTH, middle_lon), (middle_lat, middle_lon, NORTH, EAST)):
        reply = send(SERVER, data={"data": query(box, date)}, headers=WHO, timeout=200)
        reply.raise_for_status()
        answer = reply.json()
        if "remark" in answer:                       # Overpass reports a timeout here, and the data is then incomplete
            raise RuntimeError(f"The server stopped early: {answer['remark']}. Try again later.")
        for e in map(to_point, answer["elements"]):
            if e["lat"] is not None:
                points[(e["type"], e["id"])] = e
        print(f"  {len(points)} places so far")
        time.sleep(pause)
    return clean_points(points.values())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", default=None, help="YYYY-MM-DD")
    date = parser.parse_args().date
    day = datetime.date.fromisoformat(date) if date else datetime.date.today()
    points = download(date)
    if len(points) < 5000:
        raise SystemExit(f"Only {len(points)} places came back, so something went wrong. Nothing was saved.")
    RAW.mkdir(parents=True, exist_ok=True)
    target = RAW / ("points_fresh.json" if date is None else f"points_{day}.json")
    target.write_text(json.dumps({"date": str(day), "source": "overpass", "points": points}, ensure_ascii=False), encoding="utf-8")
    print(f"saved {len(points)} places in {target.name}")


if __name__ == "__main__":
    main()
