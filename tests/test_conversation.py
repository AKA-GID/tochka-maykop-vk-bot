from contextlib import closing
import sqlite3

from vk_worker import Photos, Temporary, Worker, geo_from, tick

from .fixtures import PHOTO, WorkerCase, incoming, point

class Conversation(WorkerCase):
    def test_multi_message_with_attachment_and_confirmation(self):
        # Location and photo can precede the category.
        for event in (incoming(1, geo=point()), incoming(2, attachments=[PHOTO]), incoming(3, "фонарь"),
                      incoming(4, "Фонарь не горит"), incoming(5, "отправить")):
            self.assertTrue(self.worker.event(9, event))
        digest, data = self.backend.report.call_args.args
        self.assertEqual(len(digest), 64)
        self.assertEqual(data["category"], "lighting")
        self.assertEqual(data["description"], "Фонарь не горит")
        self.assertEqual((data["lat"], data["lon"]), (44.6084, 40.1))
        self.assertTrue(data["photo"].startswith("data:image/jpeg;base64,"))
        self.assertEqual(set(data), {"category", "lat", "lon", "photo", "description"})
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM draft").fetchone()[0], 0)
        self.assertIn("31", self.vk.send.call_args.args[2])
        self.assertFalse(self.worker.event(9, incoming(5, "отправить")))
        self.backend.report.assert_called_once()

    def test_persistence_and_retry_use_same_key(self):
        self.worker.event(9, incoming(1, "яма"))
        self.worker.event(9, incoming(2, "Яма у остановки", geo=point()))
        with closing(sqlite3.connect(self.temp.name + "/worker.sqlite")) as db:
            restarted = Worker(db, self.vk, self.backend, Photos(self.transport, False))
            self.vk.send.side_effect = [Temporary(), None]
            with self.assertRaises(Temporary):
                restarted.event(9, incoming(3, "отправить"))
            restarted.event(9, incoming(3, "отправить"))
        self.assertEqual(self.backend.report.call_args_list[0], self.backend.report.call_args_list[1])

    def test_unsupported_requires_explicit_skip(self):
        self.worker.photos.enabled = False
        for event in (incoming(1, "дерево"), incoming(2, "Засохло", geo=point(), attachments=[PHOTO]),
                      incoming(3, "отправить")):
            self.worker.event(9, event)
        self.backend.report.assert_not_called()
        self.transport.bytes.assert_not_called()
        self.worker.event(9, incoming(4, "без фото"))
        self.worker.event(9, incoming(5, "отправить"))
        self.assertNotIn("photo", self.backend.report.call_args.args[1])

    def test_filters_and_location(self):
        e = incoming(1, peer=2000000001)
        e["object"]["message"]["from_id"] = 8
        self.assertFalse(self.worker.event(9, e))
        self.assertFalse(self.worker.event(9, incoming(2, group=10)))
        self.assertFalse(self.worker.event(9, incoming(3, out=1)))
        for bad in ({"coordinates": "NaN 10"}, {"coordinates": "91 20"},
                    {"coordinates": {"latitude": True, "longitude": 180}}):
            self.assertIsNone(geo_from({"geo": bad}))
        self.backend.report.assert_not_called()

    def test_cursor_advance_and_expiration(self):
        self.vk.poll.return_value = {"ts": "111", "updates": [incoming(1, "мусор")]}
        state = {"server": "https://lp.vk.com/wh9", "key": "fake"}
        self.assertEqual(tick(self.vk, self.worker, 9, state, "100"), (state, "111"))
        self.assertEqual(self.worker.cursor(9), "111")
        self.vk.poll.return_value = {"failed": 1, "ts": "115"}
        self.assertEqual(tick(self.vk, self.worker, 9, state, "111"), (state, "115"))
        self.vk.poll.return_value = {"failed": 2}
        renewed = {"ts": "125", "key": "fresh"}
        self.vk.longpoll_server.return_value = renewed
        self.assertEqual(tick(self.vk, self.worker, 9, state, "115"), (renewed, "115"))
        self.vk.poll.return_value = {"failed": 3}
        self.assertEqual(tick(self.vk, self.worker, 9, state, "115"), (renewed, "125"))
