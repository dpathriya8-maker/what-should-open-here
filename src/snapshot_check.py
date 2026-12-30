"""Phase 3 evidence. Can this map tell us which shops closed?

    python -m src.snapshot_check              counts closure marks in the current points file
    python -m src.snapshot_check OLD NEW      also compares two dated downloads, shop by shop

A shop that is missing from the newer download may have closed, but it may also have been moved, merged or
deleted by a map editor. So "missing" is reported as "missing", never as "closed".
"""
import json
import sys

from .build_table import is_business, points_file, types_of
from .config import REPORTS


def closure_marks(points):
    """How many places carry any sign of having closed?"""
    shops = [p for p in points if is_business(p["tags"])]
    closed = [p for p in points if p["tags"].get("disused:shop") or p["tags"].get("shop") == "vacant"
              or p["tags"].get("disused:amenity") in ("fast_food", "restaurant", "cafe", "pharmacy", "bar")]
    return {"shops": len(shops), "marked_closed": len(closed)}


def compare(old, new):
    """Follow each old shop, by its map id, into the newer download."""
    new_by_id = {p["id"]: p for p in new}
    shops = [p for p in old if types_of(p["tags"])]
    kept = [p for p in shops if p["id"] in new_by_id]
    same = [p for p in kept if types_of(new_by_id[p["id"]]["tags"]) == types_of(p["tags"])]
    return {"old_shops": len(shops), "still_on_map": len(kept), "still_same_type": len(same),
            "missing": len(shops) - len(kept)}


def main():
    result = {"source": points_file().name}
    result.update(closure_marks(json.loads(points_file().read_text(encoding="utf-8"))["points"]))
    if len(sys.argv) == 3:
        old, new = (json.loads(open(f, encoding="utf-8").read()) for f in sys.argv[1:])
        result["compare"] = {"from": old["date"], "to": new["date"], **compare(old["points"], new["points"])}
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "closure_check.json").write_text(json.dumps(result, indent=1))
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
