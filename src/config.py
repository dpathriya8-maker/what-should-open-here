"""Every setting in one place: the study area, the grid, the shop types and the survey areas."""
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]          # the project folder
RAW = ROOT / "data" / "raw"                         # downloads
PROCESSED = ROOT / "data" / "processed"             # cleaned tables
REPORTS = ROOT / "reports"                          # real results only
APP_DATA = ROOT / "app" / "data"                    # small files the app reads

# --- the grid -----------------------------------------------------------------
# Same flat projection as the city map source, so 500 m squares line up with its 2 km squares.
LAT_MAX, LAT_MIN = 28.89, 28.33
LON_MIN, LON_MAX = 76.83, 77.56
METRES_PER_LON = 111320 * math.cos(math.radians((LAT_MIN + LAT_MAX) / 2))
METRES_PER_LAT = 110574
CELL_M = 500                                        # one square = 500 m x 500 m
BLOCK_CELLS = 6                                     # one test block = 6 x 6 squares = 3 km x 3 km

# the part of Delhi the app covers: (south, west, north, east)
SOUTH_DELHI = (28.48, 77.13, 28.61, 77.31)


def to_metres(lon, lat):
    """Longitude/latitude -> metres east and metres south of the grid corner."""
    return (lon - LON_MIN) * METRES_PER_LON, (LAT_MAX - lat) * METRES_PER_LAT


def to_lonlat(x, y):
    """The way back: metres -> longitude/latitude."""
    return LON_MIN + x / METRES_PER_LON, LAT_MAX - y / METRES_PER_LAT


def cell_of(lon, lat):
    """Which 500 m square is this point in? Returns (column, row)."""
    x, y = to_metres(lon, lat)
    return int(x // CELL_M), int(y // CELL_M)


# --- the shop types -------------------------------------------------------------
# name: (label shown in the app, rule on the OpenStreetMap tags)
TYPES = {
    "fast_food":   ("Fast food & momos",       lambda t: t.get("amenity") == "fast_food"),
    "restaurant":  ("Restaurant",              lambda t: t.get("amenity") == "restaurant"),
    "cafe":        ("Cafe",                    lambda t: t.get("amenity") == "cafe"),
    "convenience": ("Convenience store",       lambda t: t.get("shop") == "convenience"),
    "supermarket": ("Supermarket",             lambda t: t.get("shop") == "supermarket"),
    "pharmacy":    ("Pharmacy",                lambda t: t.get("amenity") == "pharmacy" or t.get("shop") == "chemist"),
    "salon":       ("Salon",                   lambda t: t.get("shop") in ("hairdresser", "beauty")),
    "gym":         ("Gym",                     lambda t: t.get("leisure") == "fitness_centre" or t.get("amenity") == "gym"),
    "clothes":     ("Clothes shop",            lambda t: t.get("shop") == "clothes"),
    "bakery":      ("Bakery & sweets",         lambda t: t.get("shop") in ("bakery", "confectionery")),
    "dairy":       ("Dairy booth",             lambda t: t.get("shop") == "dairy"),
    "greengrocer": ("Fruit & vegetable shop",  lambda t: t.get("shop") == "greengrocer"),
    "stationery":  ("Books & stationery",      lambda t: t.get("shop") in ("stationery", "books")),
    "mobile":      ("Mobile & electronics",    lambda t: t.get("shop") in ("mobile_phone", "electronics")),
}
# Fixed BEFORE any model was trained: a type needs at least this much data to be tested at all.
MIN_SHOPS, MIN_CELLS = 60, 40

# --- the survey areas (final outside test; never used for training) -----------------
# lat/lon is a point in the area. The patch to walk is the 500 m grid square that contains it.
SURVEY_AREAS = {
    "SDA":           (28.5468, 77.1965),    # SDA market
    "Hauz Khas":     (28.5536, 77.1947),    # Hauz Khas Village
    "Ber Sarai":     (28.5485, 77.1814),
    "Satya Niketan": (28.5879, 77.1690),
    "Green Park":    (28.5557, 77.2021),    # Green Park market
    "Kamla Nagar":   (28.6807, 77.2040),
}
# survey sheet category -> our type name
SURVEY_CATEGORIES = {"momos_fast_food": "fast_food", "cafe": "cafe", "convenience": "convenience",
                     "pharmacy": "pharmacy", "salon": "salon", "gym": "gym"}
