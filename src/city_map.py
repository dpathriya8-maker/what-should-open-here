"""Reads the compact city-map files (one per 2 km square) into shapes, in metres.

File format (written by the isometric-delhi project, little-endian):
  'DLH2', number of areas (u16), lines (u16), buildings (u32), then the shapes.
  Coordinates are decimetres from the square's own corner.
"""
import struct
from pathlib import Path

import numpy as np

from .config import RAW

SQUARE_M = 2000
AREA = {1: "residential", 2: "commercial", 3: "industrial", 4: "farmland", 5: "grass", 6: "park", 7: "forest",
        8: "sand", 9: "cemetery", 10: "military", 11: "aerodrome", 12: "apron", 13: "pitch", 14: "water",
        15: "railway", 16: "construction", 17: "plaza"}
LINE = {1: "motorway", 2: "trunk", 3: "primary", 4: "secondary", 5: "tertiary", 6: "street", 7: "service",
        8: "rail", 9: "runway", 10: "taxiway", 11: "river", 12: "canal", 13: "drain", 14: "metro", 15: "pedestrian"}
KIND = {0: "other", 1: "house", 2: "apartments", 3: "commercial", 4: "industrial", 5: "religious", 6: "civic",
        7: "school", 8: "hut"}


def read_square(path):
    """One file -> (areas, lines, buildings). Positions are metres from the grid's north-west corner."""
    cx, cy = (int(v) for v in Path(path).stem.split("_"))
    corner = np.array([cx * SQUARE_M, cy * SQUARE_M], dtype=float)
    data = Path(path).read_bytes()
    magic, n_areas, n_lines, n_buildings = struct.unpack_from("<4sHHI", data, 0)
    if magic != b"DLH2":
        raise ValueError(f"{path}: not a city-map file")
    at = 12

    def points(n):
        nonlocal at
        xy = np.frombuffer(data, dtype="<i2", count=2 * n, offset=at).reshape(-1, 2) / 10 + corner
        at += 4 * n
        return xy

    areas, lines, buildings = [], [], []
    for _ in range(n_areas):
        kind, rings = struct.unpack_from("<BB", data, at)
        at += 2
        shape = []
        for _ in range(rings):
            (n,) = struct.unpack_from("<H", data, at)
            at += 2
            shape.append(points(n))
        areas.append((AREA[kind], shape))
    for _ in range(n_lines):
        kind, flags, n = struct.unpack_from("<BBH", data, at)
        at += 4
        lines.append((LINE[kind], points(n)))
    for _ in range(n_buildings):
        height, kind, n = struct.unpack_from("<BBB", data, at)
        at += 3
        buildings.append((height, KIND[kind], points(n)))
    if at != len(data):
        raise ValueError(f"{path}: {len(data) - at} bytes left over")
    return areas, lines, buildings


def all_squares(folder=RAW / "city_cells"):
    return sorted(Path(folder).glob("*_*.bin"))
