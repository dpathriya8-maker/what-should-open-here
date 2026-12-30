"""Step 2. Turn maps into one table: 1 row = one 500 m square.

    python -m src.build_table

Writes data/processed/cells.csv (area facts + shop counts) and shops.json (cleaned shops).
Shop types never appear inside each other's features by accident: see other_shops().
"""
import json
from collections import defaultdict

import numpy as np
import pandas as pd
from shapely import STRtree
from shapely.geometry import LineString, Point, Polygon, box, shape
from shapely.validation import make_valid

from .city_map import all_squares, read_square
from .config import CELL_M, PROCESSED, RAW, SOUTH_DELHI, TYPES, cell_of, to_lonlat, to_metres

MAIN = {"motorway", "trunk", "primary", "secondary"}
GREEN = {"park", "forest", "grass", "farmland"}
BIG_BUILDING_M2 = 300    # the source leaves out small buildings in crowded squares, so only big ones are comparable

ANCHORS = {              # places that bring people; none of them is a business we recommend
    "schools_colleges": lambda t: t.get("amenity") in ("school", "college", "university", "kindergarten"),
    "hospitals_clinics": lambda t: t.get("amenity") in ("hospital", "clinic", "doctors", "dentist"),
    "offices": lambda t: "office" in t,
    "banks_atms": lambda t: t.get("amenity") in ("bank", "atm"),
    "hotels": lambda t: t.get("tourism") in ("hotel", "guest_house", "hostel"),
    "markets_cinemas": lambda t: t.get("amenity") in ("marketplace", "cinema") or t.get("shop") == "mall",
}


def points_file():
    """A fresh download (points_fresh.json) wins over the 2019 snapshot."""
    fresh = RAW / "points_fresh.json"
    return fresh if fresh.exists() else RAW / "points_2019.json"


def types_of(tags):
    return [name for name, (_, rule) in TYPES.items() if rule(tags)]


def is_business(tags):
    """Any shop or eating place, whether or not we recommend its type."""
    return bool(types_of(tags)) or ("shop" in tags and tags["shop"] not in ("vacant", "no")) \
        or tags.get("amenity") in ("bar", "pub", "ice_cream", "food_court")


def find_shops(points):
    """Businesses, with double entries removed (same type and name within 60 m)."""
    shops, seen = [], defaultdict(list)
    for p in points:
        if not is_business(p["tags"]):
            continue
        x, y = to_metres(p["lon"], p["lat"])
        kinds = types_of(p["tags"])
        name = p["tags"].get("name", "").strip()
        key = (tuple(kinds) or p["tags"].get("shop"), name.lower())
        if name and any(abs(x - a) < 60 and abs(y - b) < 60 for a, b in seen[key]):
            continue
        seen[key].append((x, y))
        shops.append({"id": p["id"], "name": name, "types": kinds, "lat": p["lat"], "lon": p["lon"], "x": x, "y": y})
    return shops


def other_shops(cells, shops):
    """For every type: how many OTHER businesses are in the square and in the 8 squares around it.

    A place that is itself of the target type is never counted, not even if it also carries a second
    type. Otherwise the answer (own count) would leak in through this feature.
    """
    columns = {}
    index = {c: i for i, c in enumerate(zip(cells["col"], cells["row"]))}
    for name in TYPES:
        here = np.zeros(len(cells))
        around = np.zeros(len(cells))
        for s in shops:
            if name in s["types"]:
                continue
            col, row = int(s["x"] // CELL_M), int(s["y"] // CELL_M)
            for dc in (-1, 0, 1):
                for dr in (-1, 0, 1):
                    i = index.get((col + dc, row + dr))
                    if i is not None:
                        if dc == dr == 0:
                            here[i] += 1
                        else:
                            around[i] += 1
        columns[f"others_here__{name}"] = here
        columns[f"others_around__{name}"] = around
    return pd.DataFrame(columns, index=cells.index)


def land_and_roads(cells):
    """Road length, land-use shares and big buildings per square, from the 2026 city map."""
    out = {k: defaultdict(float) for k in ("main_road_m", "local_road_m", "street_m", "service_road_m", "residential_share",
                                           "commercial_share", "industrial_share", "green_share", "military_share",
                                           "big_floor_m2", "_height_area", "_area")}
    wanted = set(zip(cells["col"], cells["row"]))
    full = CELL_M * CELL_M

    def split(geom, add):
        x0, y0, x1, y1 = geom.bounds
        for col in range(int(x0 // CELL_M), int(x1 // CELL_M) + 1):
            for row in range(int(y0 // CELL_M), int(y1 // CELL_M) + 1):
                if (col, row) in wanted:
                    piece = geom.intersection(box(col * CELL_M, row * CELL_M, (col + 1) * CELL_M, (row + 1) * CELL_M))
                    if not piece.is_empty:
                        add((col, row), piece)

    for path in all_squares():
        areas, lines, buildings = read_square(path)
        for kind, rings in areas:
            column = {"residential": "residential_share", "commercial": "commercial_share",
                      "industrial": "industrial_share", "military": "military_share"}.get(kind)
            column = "green_share" if kind in GREEN else column
            if column and len(rings[0]) >= 3:
                shape_ = make_valid(Polygon(rings[0], [r for r in rings[1:] if len(r) >= 3]))
                split(shape_, lambda c, p, k=column: out[k].__setitem__(c, out[k][c] + p.area / full))
        for kind, xy in lines:
            column = "main_road_m" if kind in MAIN else {"tertiary": "local_road_m", "street": "street_m",
                                                         "pedestrian": "street_m", "service": "service_road_m"}.get(kind)
            if column and len(xy) >= 2:
                split(LineString(xy), lambda c, p, k=column: out[k].__setitem__(c, out[k][c] + p.length))
        for height, _, xy in buildings:
            x, y = xy[:, 0], xy[:, 1]
            size = abs(np.dot(x, np.roll(y, 1)) - np.dot(y, np.roll(x, 1))) / 2
            if size >= BIG_BUILDING_M2:
                c = (int(x.mean() // CELL_M), int(y.mean() // CELL_M))
                out["big_floor_m2"][c] += size * max(1, round(height / 3.2))
                out["_height_area"][c] += size * height
                out["_area"][c] += size
    keys = list(zip(cells["col"], cells["row"]))
    table = pd.DataFrame({k: [v[c] for c in keys] for k, v in out.items()}, index=cells.index)
    for column in [c for c in table if c.endswith("_share")]:
        table[column] = table[column].clip(0, 1)                     # overlapping map shapes can add up to more than 1
    table["building_height_m"] = (table["_height_area"] / table["_area"]).fillna(0)
    return table.drop(columns=["_height_area", "_area"])


def main():
    PROCESSED.mkdir(parents=True, exist_ok=True)
    source = json.loads(points_file().read_text(encoding="utf-8"))
    points = source["points"]

    # 1) the squares whose centre lies in Delhi
    boundary = shape(json.loads((RAW / "delhi_boundary.geojson").read_text())["features"][0]["geometry"])
    rows = []
    for col in range(int(to_metres(77.56, 28.33)[0] // CELL_M)):
        for row in range(int(to_metres(77.56, 28.33)[1] // CELL_M)):
            lon, lat = to_lonlat((col + .5) * CELL_M, (row + .5) * CELL_M)
            if boundary.contains(Point(lon, lat)):
                rows.append((col, row, lat, lon))
    cells = pd.DataFrame(rows, columns=["col", "row", "lat", "lon"])
    s, w, n, e = SOUTH_DELHI
    cells["south_delhi"] = cells["lat"].between(s, n) & cells["lon"].between(w, e)

    # 2) shops of each type
    shops = find_shops(points)
    index = {c: i for i, c in enumerate(zip(cells["col"], cells["row"]))}
    for name in TYPES:
        counts = np.zeros(len(cells), dtype=int)
        for shop in shops:
            i = index.get((int(shop["x"] // CELL_M), int(shop["y"] // CELL_M)))
            if i is not None and name in shop["types"]:
                counts[i] += 1
        cells[f"n__{name}"] = counts

    # 3) area facts
    cells = pd.concat([cells, land_and_roads(cells)], axis=1)
    centre = np.array([[(c + .5) * CELL_M, (r + .5) * CELL_M] for c, r in zip(cells["col"], cells["row"])])

    stations = [p for p in points if p["tags"].get("railway") == "station" and p["tags"].get("station") in ("subway", "light_rail")]
    tree = STRtree([Point(*to_metres(p["lon"], p["lat"])) for p in stations])
    nearest, distance = tree.query_nearest([Point(*c) for c in centre], return_distance=True, all_matches=False)
    cells["metro_km"] = distance / 1000

    def near(rule, reach=1):
        total = np.zeros(len(cells))
        for p in points:
            if rule(p["tags"]):
                col, row = cell_of(p["lon"], p["lat"])
                for dc in range(-reach, reach + 1):
                    for dr in range(-reach, reach + 1):
                        i = index.get((col + dc, row + dr))
                        if i is not None:
                            total[i] += 1
        return total

    cells["bus_stops_near"] = near(lambda t: t.get("highway") == "bus_stop")
    for name, rule in ANCHORS.items():
        cells[f"{name}_near"] = near(rule)

    # 4) how carefully people have mapped this area (trees, benches, crossings...): thin mapping looks like "no shops"
    cells["map_detail"] = near(lambda t: not is_business(t) and not any(r(t) for r in ANCHORS.values())
                               and t.get("highway") != "bus_stop" and "place" not in t and "railway" not in t)

    cells = pd.concat([cells, other_shops(cells, shops)], axis=1)
    cells["shops_date"] = source["date"]
    cells.to_csv(PROCESSED / "cells.csv", index=False)
    (PROCESSED / "shops.json").write_text(json.dumps({"date": source["date"], "shops": shops}, ensure_ascii=False), encoding="utf-8")
    print(f"{len(cells)} squares in Delhi, {int(cells['south_delhi'].sum())} in South Delhi, {len(shops)} businesses ({source['date']})")
    summary = pd.DataFrame({t: {"delhi": cells[f"n__{t}"].sum(), "squares": (cells[f"n__{t}"] > 0).sum(),
                                "south_delhi": cells.loc[cells.south_delhi, f"n__{t}"].sum()} for t in TYPES}).T
    print(summary.to_string())


if __name__ == "__main__":
    main()
