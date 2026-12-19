import json
import time
from contextlib import contextmanager


class DraftStore:
    def __init__(self, db):
        self.db = db
        db.executescript("""
            PRAGMA secure_delete=ON;
            CREATE TABLE IF NOT EXISTS seen (g INTEGER, peer INTEGER, ev TEXT, t INTEGER,
              PRIMARY KEY(g,peer,ev));
            CREATE TABLE IF NOT EXISTS draft (g INTEGER, peer INTEGER, state TEXT, t INTEGER,
              PRIMARY KEY(g,peer));
            CREATE TABLE IF NOT EXISTS cursor (g INTEGER PRIMARY KEY, ts TEXT NOT NULL);
        """)

    def cursor(self, group):
        row = self.db.execute("SELECT ts FROM cursor WHERE g=?", (group,)).fetchone()
        return row[0] if row else None

    def checkpoint(self, group, ts):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO cursor(g,ts) VALUES(?,?)", (group, str(ts)))
            self.db.execute("DELETE FROM seen WHERE t < ?", (int(time.time()) - 7 * 86400,))
            self.db.execute("DELETE FROM draft WHERE t < ?", (int(time.time()) - 86400,))

    @contextmanager
    def event(self, group, peer, digest, now):
        # Keep the receipt provisional until both the report and reply succeed.
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            receipt = self.db.execute("INSERT OR IGNORE INTO seen VALUES(?,?,?,?)", (group, peer, digest, now))
            yield bool(receipt.rowcount)

    def load(self, group, peer, now):
        row = self.db.execute("SELECT state FROM draft WHERE g=? AND peer=? AND t>=?",
                              (group, peer, now - 86400)).fetchone()
        return json.loads(row[0]) if row else {}

    def save(self, group, peer, draft, now):
        if draft:
            self.db.execute("INSERT OR REPLACE INTO draft VALUES(?,?,?,?)", (group, peer, json.dumps(draft), now))
        else:
            self.db.execute("DELETE FROM draft WHERE g=? AND peer=?", (group, peer))
