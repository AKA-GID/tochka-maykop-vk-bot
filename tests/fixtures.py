import sqlite3
import tempfile
import unittest
from unittest.mock import Mock

from vk_worker import Backend, Photos, VK, Worker

def incoming(e, text="", *, peer=7, group=9, **fields):
    return {"type": "message_new", "group_id": group, "event_id": str(e),
            "object": {"message": {"text": text, "peer_id": peer, "from_id": peer, **fields}}}


def point():
    return {"coordinates": {"latitude": 44.6084, "longitude": 40.1}}


JPEG = b"\xff\xd8demonstration\xff\xd9"
PHOTO = {"type": "photo", "photo": {"sizes": [{"width": 800, "url": "https://sun9-81.userapi.com/test.jpg"}]}}

class WorkerCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = sqlite3.connect(self.temp.name + "/worker.sqlite")
        self.addCleanup(self.db.close)
        self.vk = Mock(spec=VK)
        self.backend = Mock(spec=Backend)
        self.backend.report.return_value = (31, "pending")
        self.transport = Mock()
        self.transport.bytes.return_value = JPEG, "image/jpeg"
        self.worker = Worker(self.db, self.vk, self.backend, Photos(self.transport, True))
