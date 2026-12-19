"""Offline Long Poll fixture. Uses a fresh, disposable database only."""
import sqlite3
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from maykop_vk.categories import PRESETS
from maykop_vk.photos import Photos
from maykop_vk.public import server
from maykop_vk.reports import Reports
from maykop_vk.worker import Worker
from .fixtures import JPEG, PHOTO, incoming

ATTACHMENT = {"type": "photo", "photo": dict(PHOTO["photo"], id=51, owner_id=7, access_key="fixture")}


class Dialog:
    def __init__(self, db):
        transport = Mock()
        transport.bytes.return_value = JPEG, "image/jpeg"
        self.vk = Mock()
        self.worker = Worker(db, self.vk, Reports(db, 9), Photos(transport, True), {11, 12})
        self.sequence = 0

    def send(self, text="", peer=7, **fields):
        self.sequence += 1
        self.event = incoming(self.sequence, text, peer=peer, **fields)
        return self.worker.event(9, self.event)

    def payload(self, label):
        keys = self.vk.send.call_args.args[3]
        return next(b["action"]["payload"] for row in keys["buttons"] for b in row
                    if b["action"].get("label") == label)

    def press(self, label, peer=7):
        return self.send(label, peer, payload=self.payload(label))

    def submit(self, category="roads", lat=44.608, lon=40.1, description=""):
        self.send("Сообщить о проблеме")
        self.send(category)
        self.send(description, geo={"coordinates": [lat, lon]}, attachments=[ATTACHMENT])
        self.press("Отправить")


def populate(dialog):
    for category, index, lat, lon in [
        # A nearby group that splits on zoom and a pair at exactly one point.
        ("roads", 2, 44.6215, 40.114),
        ("trees", 2, 44.621098, 40.11801),
        ("trash", 2, 44.6191, 40.1144),
        ("lighting", 2, 44.6187, 40.1172),
        ("roads", 3, 44.6185, 40.1154),
        ("trash", 1, 44.602, 40.079),
        ("roads", 1, 44.602, 40.079),
        ("trees", 1, 44.6006, 40.082),
        ("other", 2, 44.613744, 40.051788),
        ("lighting", 0, 44.614266, 40.049156),
        ("other", 1, 44.615347, 40.049647),
        ("trash", 0, 44.597, 40.145),
        ("trees", 0, 44.5965, 40.149),
        ("trash", 2, 44.603, 40.061),
        ("roads", 2, 44.6145, 40.141),
        ("lighting", 2, 44.593, 40.110),
        ("roads", 4, 44.593, 40.064), ("trees", 1, 44.626184, 40.13267),
        ("lighting", 1, 44.628155, 40.05927), ("trash", 1, 44.598, 40.148),
        ("other", 3, 44.617, 40.076), ("trees", 0, 44.599, 40.089),
        ("trash", 0, 44.627, 40.105), ("lighting", 0, 44.603, 40.122),
        ("roads", 3, 44.611629, 40.098489),
    ]:
        dialog.submit(category, lat, lon, PRESETS[category][index])
        dialog.send("Модерация", 11)
        dialog.press("Одобрить", 11)


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        path = folder + "/atlas.sqlite3"
        with sqlite3.connect(path) as db:
            populate(Dialog(db))
        with server(path, 9) as http:
            print("Синтетическая карта: http://127.0.0.1:8765/api/reports", flush=True)
            http.serve_forever()
