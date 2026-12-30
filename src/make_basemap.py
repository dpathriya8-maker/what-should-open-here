"""Step 5. Draw our own light base map from the open data, so the app needs no map server, key or internet.

    python -m src.make_basemap

Writes app/data/basemap_*.json (GeoJSON) for South Delhi.
"""
import json

from shapely import unary_union
from shapely.geometry import LineString, Polygon, box, mapping
from shapely.ops import linemerge, transform
from shapely.validation import make_valid

from .build_table import points_file
from .city_map import SQUARE_M, all_squares, read_square
from .config import APP_DATA, SOUTH_DELHI, to_lonlat, to_metres

AREAS = {"park": "green", "forest": "green", "grass": "green", "farmland": "green", "cemetery": "green", "water": "water",
         "commercial": "market", "industrial": "industry", "military": "closed", "aerodrome": "closed", "residential": "homes"}
LINES = {"motorway": "main", "trunk": "main", "primary": "main", "secondary": "main", "tertiary": "local", "street": "street",
         "pedestrian": "street", "metro": "metro", "rail": "rail", "river": "river", "canal": "river", "drain": "river"}


def main():
    s, w, n, e = SOUTH_DELHI
    pad = 0.02
    x0, y0 = to_metres(w - pad, n + pad)
    x1, y1 = to_metres(e + pad, s - pad)
    frame = box(x0, y0, x1, y1)
    areas, lines = {}, {}
    for path in all_squares():
        cx, cy = (int(v) * SQUARE_M for v in path.stem.split("_"))
        if not frame.intersects(box(cx, cy, cx + SQUARE_M, cy + SQUARE_M)):
            continue
        a, l, _ = read_square(path)
        for kind, rings in a:
            if kind in AREAS and len(rings[0]) >= 3:
                areas.setdefault(AREAS[kind], []).append(make_valid(Polygon(rings[0], [r for r in rings[1:] if len(r) >= 3])))
        for kind, xy in l:
            if kind in LINES and len(xy) >= 2:
                lines.setdefault(LINES[kind], []).append(LineString(xy))

    def feature(kind, geometry):
        geometry = transform(lambda x, y, z=None: to_lonlat(x, y), geometry)
        shape = mapping(geometry)
        def short(c):
            return [round(c[0], 5), round(c[1], 5)] if isinstance(c[0], float) else [short(v) for v in c]
        return {"type": "Feature", "properties": {"kind": kind}, "geometry": {"type": shape["type"], "coordinates": short(shape["coordinates"])}}

    def polygons(shape):
        return [g for g in getattr(shape, "geoms", [shape]) if g.geom_type == "Polygon" and g.area > 400]

    land = []
    for kind, shapes in areas.items():
        whole = unary_union(shapes).intersection(frame).simplify(4)
        land += [feature(kind, g) for g in polygons(whole)]
    roads = []
    for kind, shapes in lines.items():
        joined = linemerge(unary_union(shapes)) if kind != "street" else linemerge(shapes)
        for g in getattr(joined, "geoms", [joined]):
            g = g.simplify(3)
            if g.length > 15 and frame.intersects(g):
                roads.append(feature(kind, g))
    stations = [{"type": "Feature", "properties": {"name": p["tags"].get("name", "")}, "geometry": {"type": "Point", "coordinates": [p["lon"], p["lat"]]}}
                for p in json.loads(points_file().read_text(encoding="utf-8"))["points"]
                if p["tags"].get("railway") == "station" and p["tags"].get("station") == "subway"
                and s - pad < p["lat"] < n + pad and w - pad < p["lon"] < e + pad]
    for name, features in (("land", land), ("roads", roads), ("metro", stations)):
        text = json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False, separators=(",", ":"))
        (APP_DATA / f"basemap_{name}.json").write_text(text, encoding="utf-8")
        print(name, len(features), round(len(text) / 1e6, 2), "MB")


if __name__ == "__main__":
    main()
