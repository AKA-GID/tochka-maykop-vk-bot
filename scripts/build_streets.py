"""Build the offline Maykop place index from two local Overpass JSON extracts."""
import gzip
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from maykop_vk.geography import in_city, meters


def street_name(value):
    name = " ".join(value.split())
    if not re.fullmatch(r"[а-яёА-ЯЁ0-9 .–—-]{3,70}", name):
        return None
    for word, prefix in [("улица", "ул."), ("переулок", "пер."), ("проезд", "пр-д"), ("шоссе", "ш.")]:
        if name.lower().startswith(word + " "):
            return prefix + name[len(word):]
        if name.lower().endswith(" " + word):
            return prefix + " " + name[:-(len(word)+1)]
    return name


def build(ways, houses):
    streets, places = [], set()
    nodes = defaultdict(set)
    links = defaultdict(set)
    coords = {}
    for way in ways:
        label = street_name(way["tags"]["name"])
        if not label or way["tags"]["highway"] in {"steps", "cycleway", "footway", "construction", "path"}:
            continue
        line = []
        for node, pos in zip(way["nodes"], way["geometry"], strict=True):
            lat, lon = pos["lat"], pos["lon"]
            if not in_city(lat, lon):
                if len(line) > 1:
                    streets.append((label, line))
                line = []
                continue
            nodes[node].add(label)
            coords[node] = meters(lat, lon)
            line.append(coords[node])
        if len(line) > 1:
            streets.append((label, line))
        for a, b in zip(way["nodes"], way["nodes"][1:]):
            links[a].add(b)
            links[b].add(a)

    # Shared OSM nodes only. Two nearby roads or a bridge are not a crossing.
    for node, names in nodes.items():
        if len(names) == 2 and len(links[node]) >= 3:
            places.add((*coords[node], " / ".join(sorted(names))))

    known = {label for label, _ in streets}
    for house in houses:
        tags = house["tags"]
        pos = house.get("center", house)
        name = street_name(tags["addr:street"])
        number = tags["addr:housenumber"].strip()
        if (name not in known or tags.get("addr:city", "Майкоп") != "Майкоп"
                or not re.fullmatch(r"[0-9]{1,4}[а-яА-Яa-zA-Z]?(?:[/ -][0-9]{1,3}[а-яА-Яa-zA-Z]?)?", number)):
            continue
        if in_city(pos["lat"], pos["lon"]):
            places.add((*meters(pos["lat"], pos["lon"]), f"{name}, у д. {number}"))
    return {"streets": sorted(streets), "places": sorted(places)}


if __name__ == "__main__":
    ways, houses = (json.loads(Path(path).read_text(encoding="utf-8"))["elements"]
                    for path in sys.argv[1:])
    data = build(ways, houses)
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
    (ROOT / "maykop_vk/streets.json.gz").write_bytes(gzip.compress(payload, mtime=0))
    print(len(data["streets"]), "ways,", len(data["places"]), "landmarks")
