"""Maykop settlement limits and offline, approximate street labels."""
import gzip
import json
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

_DATA = Path(__file__).parent
BOUNDARY = json.loads((_DATA / "maykop.json").read_text(encoding="utf-8"))
_EDGES = list(zip(BOUNDARY, BOUNDARY[1:]))
_CELL = 120


@lru_cache(maxsize=8192)
def in_city(lat, lon):
    """Even-odd containment in the OSM city ring (lon, lat), including its edge."""
    inside = False
    for (x, y), (u, v) in _EDGES:
        if min(y, v) <= lat <= max(y, v) and min(x, u) <= lon <= max(x, u):
            if abs((lon-x)*(v-y) - (lat-y)*(u-x)) <= 1e-14:
                return True
        if (y > lat) != (v > lat) and lon < x + (u-x)*(lat-y)/(v-y):
            inside = not inside
    return inside


def meters(lat, lon):
    # Local equirectangular projection at 44.6° N, accurate enough within a block.
    return round((lon - 40) * 79400), round((lat - 44.5) * 111100)


@lru_cache(maxsize=1)
def _index():
    with gzip.open(_DATA / "streets.json.gz", "rt", encoding="utf-8") as file:
        data = json.load(file)
    grid = defaultdict(list)
    for x, y, label in data["places"]:
        grid[x // _CELL, y // _CELL].append((x, y, x, y, label))
    for label, line in data["streets"]:
        for (x, y), (u, v) in zip(line, line[1:]):
            if (x, y) == (u, v):  # Rounding to metres may collapse a short segment.
                continue
            for i in range(min(x, u) // _CELL, max(x, u) // _CELL + 1):
                for j in range(min(y, v) // _CELL, max(y, v) // _CELL + 1):
                    grid[i, j].append((x, y, u, v, label))
    return grid


@lru_cache(maxsize=8192)
def place_label(lat, lon):
    """Prioritize a real junction, then a nearby numbered house, then the street."""
    if not in_city(lat, lon):
        return "За пределами Майкопа"
    x, y = meters(lat, lon)
    grid = _index()
    nearest = (3, 0, "Майкоп · точка на карте")
    for i in range(x // _CELL - 1, x // _CELL + 2):
        for j in range(y // _CELL - 1, y // _CELL + 2):
            for a, b, u, v, label in grid.get((i, j), ()):
                dx, dy = u - a, v - b
                if dx or dy:
                    t = ((x-a)*dx + (y-b)*dy) / (dx*dx + dy*dy)
                    t = max(0, min(1, t))
                    distance = (x-a-t*dx)**2 + (y-b-t*dy)**2
                    if distance <= _CELL**2:
                        nearest = min(nearest, (2, distance, label))
                else:
                    distance = (x-a)**2 + (y-b)**2
                    junction = " / " in label
                    if distance <= (24 if junction else 35)**2:
                        nearest = min(nearest, (0 if junction else 1, distance, label))
    return nearest[2]
