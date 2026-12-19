"""The local backend shares the worker's IMMEDIATE event transaction."""
import re
from typing import NamedTuple

from .categories import CATEGORIES, PRESETS, preset
from .geography import in_city, place_label
from .transport import ConfigError, InputRejected


def moderator_ids(raw):
    if not raw.strip():
        return frozenset()
    values = [s.strip() for s in raw.split(",")]
    if not all(re.fullmatch(r"[1-9][0-9]{0,9}", s) and int(s) < 2_000_000_000 for s in values):
        raise ConfigError("Проверьте VK_MODERATOR_IDS.")
    return frozenset(map(int, values))


def public_title(category, text):
    return text if text in PRESETS[category] else "Проблема на карте"


class Item(NamedTuple):
    id: int
    version: int
    category: str
    description: str
    lat: float
    lon: float
    attachment: str | None
    title: str


class Reports:
    def __init__(self, db, group):
        self.db, self.group = db, group
        db.executescript("""
            CREATE TABLE IF NOT EXISTS reports (
                id INTEGER PRIMARY KEY, g INTEGER NOT NULL, receipt TEXT UNIQUE NOT NULL,
                version INTEGER NOT NULL DEFAULT 1,
                status TEXT NOT NULL DEFAULT 'pending'
                  CHECK(status IN ('pending','approved','rejected','clarification')),
                category TEXT NOT NULL, description TEXT NOT NULL, attachment TEXT,
                title TEXT NOT NULL,
                lat REAL NOT NULL CHECK(lat BETWEEN 44.545 AND 44.68),
                lon REAL NOT NULL CHECK(lon BETWEEN 39.97 AND 40.205)
            );
            CREATE INDEX IF NOT EXISTS queue ON reports(g,status,id);
            CREATE TABLE IF NOT EXISTS decisions (
                report_id INTEGER NOT NULL, version INTEGER NOT NULL, moderator INTEGER NOT NULL,
                changed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                old_category TEXT NOT NULL, new_category TEXT NOT NULL,
                old_title TEXT NOT NULL, new_title TEXT NOT NULL,
                old_status TEXT NOT NULL, new_status TEXT NOT NULL,
                PRIMARY KEY(report_id,version)
            );
        """)

    def report(self, event_hash, data):
        if data["category"] not in CATEGORIES or not in_city(data["lat"], data["lon"]):
            raise InputRejected()
        self.db.execute("""
            INSERT INTO reports(g,receipt,category,description,lat,lon,attachment,title)
            VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(receipt) DO NOTHING
        """, (self.group, event_hash, data["category"], data.get("description", ""),
              data["lat"], data["lon"], data.get("attachment"),
              public_title(data["category"], data.get("title", data.get("description")))))
        return self.db.execute("SELECT id,status FROM reports WHERE g=? AND receipt=?",
                               (self.group, event_hash)).fetchone()

    def queue(self, after=0):
        count = self.db.execute("SELECT count(*) FROM reports WHERE g=? AND status='pending'",
                                (self.group,)).fetchone()[0]
        row = self.db.execute("""
            SELECT id,version,category,description,lat,lon,attachment,title FROM reports
            WHERE g=? AND status='pending' ORDER BY id<=?,id LIMIT 1
        """, (self.group, after)).fetchone()
        return count, Item(*row) if row else None

    def change(self, actor, number, version, action):
        row = self.db.execute("""
            SELECT category,title,description,lat,lon FROM reports WHERE g=? AND id=? AND version=? AND status='pending'
        """, (self.group, number, version)).fetchone()
        if not row:
            return False
        old, old_title, description, lat, lon = row
        if action == "approved" and not in_city(lat, lon):
            return False
        title = old_title
        if action in CATEGORIES:
            if old == action:
                return False
            category, status = action, "pending"
            title = public_title(category, description)
        elif action.startswith("title"):
            category, status = old, "pending"
            title = preset(category, action[5:])
            if not title or title == old_title:
                return False
        elif action in ("approved", "rejected", "clarification"):
            category, status = old, action
        else:
            return False
        updated = self.db.execute("""
            UPDATE reports SET category=?,status=?,title=?,version=version+1
            WHERE g=? AND id=? AND version=? AND status='pending'
        """, (category, status, title, self.group, number, version))
        if not updated.rowcount:
            return False
        self.db.execute("""
            INSERT INTO decisions(report_id,version,moderator,old_category,new_category,
                                  old_status,new_status,old_title,new_title)
            VALUES(?,?,?,?,?,'pending',?,?,?)
        """, (number, version, actor, old, category, status, old_title, title))
        return True


def public_reports(db, group):
    # Free text (including contact details) stays private even after approval.
    rows = db.execute("""
        SELECT id,category,lat,lon,title FROM reports
        WHERE g=? AND status='approved' ORDER BY id DESC
    """, (group,))
    result = []
    for number, category, lat, lon, title in rows:
        if category not in CATEGORIES or not in_city(lat, lon):
            continue
        title = public_title(category, title)
        result.append(dict(id=number, category=category, title=title,
                           place=place_label(lat, lon), lat=lat, lon=lon, status="approved"))
    return result
