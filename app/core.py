"""All facts and sums in one place. The map AND the agent call these functions, so they can never disagree."""
import json
import math
import re
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).parent / "data"
NEARBY_KM = 1.0

# How each measured feature is said in plain words: (unit text, words if it raises the number, words if it lowers it)
WORDS = {
    "others_here": ("{:.0f} other businesses are mapped in this square", "a busy shopping spot", "few other shops here"),
    "others_around": ("{:.0f} other businesses are mapped just around it", "busy streets around it", "quiet streets around it"),
    "main_road_m": ("{:.1f} km of main road", "main roads", "little main road"),
    "local_road_m": ("{:.1f} km of connecting road", "connecting roads", "few connecting roads"),
    "street_m": ("{:.1f} km of small streets", "a dense street network", "a thin street network"),
    "service_road_m": ("{:.1f} km of service lanes", "service lanes", "few service lanes"),
    "residential_share": ("{:.0%} of the land is housing", "housing", "the housing share"),
    "commercial_share": ("{:.0%} of the land is marked as market or office", "market land", "little market land"),
    "industrial_share": ("{:.0%} of the land is industrial", "industrial land", "the industrial share"),
    "green_share": ("{:.0%} of the land is park or green", "the green share", "a lot of green land"),
    "military_share": ("{:.0%} of the land is military", "the military share", "military land"),
    "big_floor_m2": ("about {:.0f},000 m2 of floor space in larger buildings", "large buildings", "few large buildings"),
    "building_height_m": ("larger buildings are about {:.0f} m tall", "building height", "building height"),
    "metro_km": ("the nearest metro station is {:.1f} km away", "metro distance", "metro distance"),
    "bus_stops_near": ("{:.0f} bus stops nearby", "bus stops", "few bus stops"),
    "schools_colleges_near": ("{:.0f} schools or colleges nearby", "schools and colleges", "few schools or colleges"),
    "hospitals_clinics_near": ("{:.0f} hospitals or clinics nearby", "hospitals and clinics", "few hospitals or clinics"),
    "offices_near": ("{:.0f} mapped offices nearby", "offices", "few mapped offices"),
    "banks_atms_near": ("{:.0f} banks or ATMs nearby", "banks and ATMs", "few banks or ATMs"),
    "hotels_near": ("{:.0f} hotels nearby", "hotels", "few hotels"),
    "markets_cinemas_near": ("{:.0f} markets, malls or cinemas nearby", "markets and cinemas", "no market or cinema mapped nearby"),
    "map_detail": ("{:.0f} other details mapped nearby", "this area is mapped in detail", "this area is mapped thinly"),
}
MANY = {"fast_food": "fast food places", "restaurant": "restaurants", "cafe": "cafes", "convenience": "convenience stores", "supermarket": "supermarkets",
        "pharmacy": "pharmacies", "salon": "salons", "gym": "gyms", "clothes": "clothes shops", "bakery": "bakeries"}
IN_KM = {"main_road_m", "local_road_m", "street_m", "service_road_m", "big_floor_m2"}


ONE = {"businesses are": "business is", "schools or colleges": "school or college", "hospitals or clinics": "hospital or clinic", "offices": "office",
       "banks or ATMs": "bank or ATM", "hotels": "hotel", "bus stops": "bus stop", "markets, malls or cinemas": "market, mall or cinema", "details": "detail"}


class OutsideArea(ValueError):
    """The place is not covered. The message is written for the person using the app."""


@lru_cache
def load(name):
    data = json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))
    if name == "areas":
        tell_apart(data["areas"])
    return data


def tell_apart(areas):
    """Several squares can share one locality name. Add the side they lie on: 'Saket, north'."""
    groups = {}
    for a in areas:
        if a["survey"]:
            a["name"] = a["survey"]                     # the survey square keeps its short name
        else:
            groups.setdefault(a["name"], []).append(a)
    for same in groups.values():
        if len(same) > 1:
            lat, lon = (sum(a[k] for a in same) / len(same) for k in ("lat", "lon"))
            for a in same:
                up, right = a["lat"] - lat, a["lon"] - lon
                side = ("north" if up > .001 else "south" if up < -.001 else "") + (" east" if right > .001 else " west" if right < -.001 else "")
                a["name"] += f", {side.strip() or 'centre'}"


@lru_cache
def areas_by_id():
    return {a["id"]: a for a in load("areas")["areas"]}


def type_labels():
    return load("areas")["types"]


def say_fact(feature, value):
    if feature == "big_floor_m2" and value < 500:
        return "almost no larger buildings"
    text = WORDS[feature][0].format(value / 1000 if feature in IN_KM else value)
    if text.startswith("1 "):                           # "1 schools or colleges" -> "1 school or college"
        for many, one in ONE.items():
            text = text.replace(many, one)
    return text


def km(lat1, lon1, lat2, lon2):
    return math.hypot((lat1 - lat2) * 110.574, (lon1 - lon2) * 111.32 * math.cos(math.radians(lat1)))


# --- find a place -------------------------------------------------------------------------------------------
def get_area(area_id):
    area = areas_by_id().get(area_id)
    if area is None:
        raise OutsideArea("That square is not on this map. Pick one inside South Delhi.")
    return area


def locate(lat, lon):
    for a in load("areas")["areas"]:
        west, south, east, north = a["box"]
        if west <= lon < east and south <= lat < north:
            return a
    raise OutsideArea("This app only covers South Delhi. Pick a place inside the marked area.")


def plain(text):
    return re.sub(r"[^a-z0-9 ]+", " ", text.lower()).strip()


ALSO_KNOWN = {"sda": "Safdarjung Development Area", "hkv": "Hauz Khas", "gk 1": "Greater Kailash I", "gk1": "Greater Kailash I",
              "gk 2": "Greater Kailash II", "gk2": "Greater Kailash II", "cr park": "Chittaranjan Park", "rk puram": "Ramakrishna Puram",
              "nfc": "New Friends Colony", "south ex": "South Extension II", "lajpat nagar": "Lajpat Nagar II",
              "iit": "IIT Delhi", "aiims": "All India Institute of Medical Sciences", "defcol": "Defence Colony"}


def search(query, limit=8):
    q = plain(query)
    if len(q) < 2:
        return []
    exact = next((a for a in load("areas")["areas"] if a["survey"] and q in (plain(a["survey"]), plain(a["survey"]) + " market")), None)
    if exact:                                            # SDA, Hauz Khas, Ber Sarai...: go to the survey square
        return [{"name": exact["survey"], "kind": "area", "lat": exact["lat"], "lon": exact["lon"], "area": exact["id"]}]
    q = plain(ALSO_KNOWN.get(q, q))
    order = {"locality": 0, "market": 1, "metro": 2}
    found = []
    for p in load("places"):
        name = plain(p["name"])
        if q in name:
            found.append((not name == q, not name.startswith(q), order[p["kind"]], len(name), p))
    found.sort(key=lambda f: f[:4])
    out = []
    for *_, p in found:
        try:
            out.append({**p, "area": locate(p["lat"], p["lon"])["id"]})
        except OutsideArea:
            continue
        if len(out) == limit:
            break
    return out


# --- what the model says --------------------------------------------------------------------------------------
MAPPED_ENOUGH = 10       # fewer businesses than this in the 9 squares around: the map is too empty to judge


def judged(area):
    return area["businesses_near"] >= MAPPED_ENOUGH


def level(area, option):
    """2 = clear gap: most squares like this have more shops. 1 = weak hint: at least a quarter have more. 0 = neither.

    Always needs at least half a shop missing, and enough of the area on the map.
    """
    if not judged(area) or option["expected"] - option["mapped"] < 0.5:
        return 0
    return 2 if option["score"] >= 50 else 1 if option["score"] >= 25 else 0


def options_for(area):
    labels = type_labels()
    rows = []
    for name, t in area["types"].items():
        reasons = []
        for feature, effect in t["reasons"]:
            value = area["facts"].get(feature)
            if feature.startswith("others_"):
                value = t["others"][feature == "others_around"]
            reasons.append({"text": say_fact(feature, value), "effect": "up" if effect > 0 else "down",
                            "times": round(math.exp(effect), 2)})
        rows.append({"type": name, "label": labels[name], "many": MANY.get(name, labels[name].lower()), **{k: t[k] for k in ("mapped", "expected", "low", "high", "score", "confidence", "notes")},
                     "reasons": reasons[:4]})
    for r in rows:
        r["level"] = level(area, r)
    rows.sort(key=lambda r: (-r["level"], -r["score"]))
    return rows


def risks(area):
    """What could make this wrong, for this very square."""
    f = area["facts"]
    out = [f"The shop map is from {nice_date()}. Shops have opened and closed since then.",
           "Most Delhi shops were never on this map. A gap can simply mean nobody mapped them."]
    if area["businesses_near"] < 10:
        out.insert(0, f"Only {area['businesses_near']} businesses are mapped in and around this square. That is too few to trust.")
    if f["military_share"] > .3:
        out.append(f"{f['military_share']:.0%} of this square is military land.")
    if f["green_share"] > .5:
        out.append(f"{f['green_share']:.0%} of this square is park, forest or farmland.")
    out.append("No data on rent, income, sales or how many people walk past.")
    return out


def nice_date():
    year, month, day = load("areas")["shops_date"].split("-")
    return f"{int(day)} {['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][int(month) - 1]} {year}"


def competitors(area, kind, limit=8):
    """Mapped shops of one type within 1 km of the centre of the square."""
    if kind not in type_labels():
        raise ValueError("unknown shop type")
    near = [{"name": s["name"] or "Name not on the map", "km": round(km(area["lat"], area["lon"], s["lat"], s["lon"]), 2),
             "lat": s["lat"], "lon": s["lon"]} for s in load("shops") if kind in s["types"]]
    near = sorted((s for s in near if s["km"] <= NEARBY_KM), key=lambda s: s["km"])
    return {"type": kind, "label": type_labels()[kind], "within_km": NEARBY_KM, "count": len(near), "shops": near[:limit]}


def similar(area):
    """Areas alike in roads, land, transport and institutions, with what is mapped there."""
    out = []
    for i in area["similar"]:
        a = areas_by_id()[i]
        out.append({"id": i, "name": a["name"], "lat": a["lat"], "lon": a["lon"], "mapped": {k: t["mapped"] for k, t in a["types"].items()}})
    return out


def facts(area):
    keys = ["street_m", "main_road_m", "residential_share", "commercial_share", "metro_km", "bus_stops_near", "schools_colleges_near",
            "hospitals_clinics_near", "offices_near", "banks_atms_near"]
    n = area["businesses_here"]
    lines = [f"{n} {'business' if n == 1 else 'businesses'} of any kind on the map here"] + [say_fact(k, area["facts"][k]) for k in keys]
    return [line[0].upper() + line[1:] for line in lines]


def report(area_id):
    """Everything about one square."""
    area = get_area(area_id)
    return {"id": area["id"], "name": area["name"], "lat": area["lat"], "lon": area["lon"], "box": area["box"], "survey": area["survey"], "judged": judged(area),
            "options": options_for(area), "facts": facts(area), "similar": similar(area), "risks": risks(area),
            "shops_date": nice_date()}


def best_areas(kind, limit=10):
    if kind not in type_labels():
        raise ValueError("unknown shop type")
    rows = []
    for a in load("areas")["areas"]:
        t = a["types"][kind]
        if level(a, t):
            rows.append({"level": level(a, t), "id": a["id"], "name": a["name"], "lat": a["lat"], "lon": a["lon"],
                         **{k: t[k] for k in ("mapped", "expected", "low", "high", "score", "confidence")}})
    rows.sort(key=lambda r: (-r["level"], -r["score"]))
    return {"type": kind, "label": type_labels()[kind], "many": MANY.get(kind, type_labels()[kind].lower()), "found": len(rows), "clear": sum(r["level"] == 2 for r in rows), "areas": rows[:limit]}


def compare(first, second):
    a, b = report(first), report(second)
    by = {o["type"]: o for o in b["options"]}
    rows = [{"type": o["type"], "label": o["label"], "a": o, "b": by[o["type"]]} for o in a["options"]]
    return {"a": {k: a[k] for k in ("id", "name", "facts")}, "b": {k: b[k] for k in ("id", "name", "facts")}, "rows": rows}


def model_test():
    """How the models did on hidden areas, in numbers a person can use."""
    test = load("test")
    rows = []
    for kind, t in test["types"].items():
        if t["kept"]:
            ours, simple = t["scores"][t["chosen"]], t["scores"][t["best_simple"]]
            rows.append({"label": t["label"], "error_cut_percent": round((1 - ours["deviance"] / simple["deviance"]) * 100), "learned_from_shops": t["shops"]})
    return {"types": rows, "shops_date": nice_date(), "judged_squares": sum(judged(a) for a in load("areas")["areas"]), "all_squares": len(load("areas")["areas"])}


# --- the cost calculator --------------------------------------------------------------------------------------
def break_even(rent, other_fixed, price, cost_per_sale, customers_per_day, days_open, setup=0):
    """Plain sums on numbers the USER typed. Nothing here is an estimate made by the app."""
    values = {"Rent": rent, "Other monthly costs": other_fixed, "Average bill": price, "Cost per bill": cost_per_sale,
              "Customers per day": customers_per_day, "Days open": days_open, "Setup money": setup}
    for label, v in values.items():
        if v is None or not math.isfinite(v) or v < 0:
            raise ValueError(f"{label} must be 0 or more.")
    if price <= 0:
        raise ValueError("Average bill must be more than 0.")
    if not 1 <= days_open <= 31:
        raise ValueError("Days open must be between 1 and 31.")
    margin = price - cost_per_sale
    fixed = rent + other_fixed
    profit = margin * customers_per_day * days_open - fixed
    need = math.ceil(round(fixed / (margin * days_open), 9)) if margin > 0 else None
    return {"sales": round(price * customers_per_day * days_open), "fixed": round(fixed), "margin": round(margin, 2),
            "profit": round(profit), "break_even_customers": need,
            "months_to_recover": round(setup / profit, 1) if setup > 0 and profit > 0 else None}
