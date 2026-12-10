import json
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs

from vk_worker import Backend, ConfigError, Photos, Temporary, VK, Worker, geo_from, main, tick


def incoming(e, text="", *, peer=7, group=9, **fields):
    return {"type": "message_new", "group_id": group, "event_id": str(e),
            "object": {"message": {"text": text, "peer_id": peer, "from_id": peer, **fields}}}


def point():
    return {"coordinates": {"latitude": 44.6084, "longitude": 40.1}}


JPEG = b"\xff\xd8demonstration\xff\xd9"
PHOTO = {"type": "photo", "photo": {"sizes": [{"width": 800, "url": "https://sun9-81.userapi.com/test.jpg"}]}}


class Conversation(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = sqlite3.connect(self.temp.name + "/worker.sqlite")
        self.addCleanup(self.db.close)
        self.vk = Mock(spec=VK)
        self.backend = Mock(spec=Backend)
        self.backend.report.return_value = 31
        self.transport = Mock()
        self.transport.bytes.return_value = JPEG, "image/jpeg"
        self.worker = Worker(self.db, self.vk, self.backend, Photos(self.transport, True))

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
        with sqlite3.connect(self.temp.name + "/worker.sqlite") as db:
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


    def buttons(self):
        keyboard = self.vk.send.call_args.args[3]
        return {json.loads(b["action"]["payload"])["tm"]: b["action"]
                for row in keyboard["buttons"] for b in row}

    def press(self, event, action, **fields):
        self.worker.event(9, incoming(event, action.get("label", ""), payload=action["payload"], **fields))

    def test_complete_native_keyboard_flow_without_typing(self):
        self.worker.event(9, incoming(1))
        self.press(2, self.buttons()["start"])
        self.assertIn("cat:lighting", self.buttons())
        self.press(3, self.buttons()["cat:lighting"])
        self.press(4, self.buttons()["desc:0"])
        location = self.buttons()["geo"]
        self.assertEqual(location["type"], "location")
        self.assertFalse(self.vk.send.call_args.args[3]["inline"])
        self.press(5, location)  # Clicking alone did not send any coordinates.
        self.assertIn("geo", self.buttons())
        self.backend.report.assert_not_called()
        self.press(6, self.buttons()["geo"], geo=point())
        self.assertIn("photo_skip", self.buttons())
        self.assertNotIn("confirm", self.buttons())
        self.press(7, self.buttons()["photo_skip"])
        self.backend.report.assert_not_called()
        self.assertIn("Фонарь не горит", self.vk.send.call_args.args[2])
        submit = self.buttons()["confirm"]
        self.press(8, submit)
        self.press(9, submit)
        self.backend.report.assert_called_once()
        self.assertEqual(self.backend.report.call_args.args[1],
                         dict(category="lighting", description="Фонарь не горит", lat=44.6084, lon=40.1))

    def test_stale_buttons_cannot_submit_or_cancel_new_or_edited_draft(self):
        self.worker.photos.enabled = False
        for e, summary in ((1, "Яма у остановки"), (4, "Яма у школы")):
            self.worker.event(9, incoming(e, "яма"))
            self.worker.event(9, incoming(e + 1, summary, geo=point()))
            if e == 1:
                old = self.buttons()
                self.press(3, old["cancel"])
        self.press(6, old["confirm"])
        self.press(7, old["cancel"])
        self.backend.report.assert_not_called()
        current = self.buttons()["confirm"]
        self.worker.event(9, incoming(8, "Яма рядом со школой"))
        self.press(9, current)
        self.backend.report.assert_not_called()
        self.press(10, self.buttons()["confirm"])
        self.assertEqual(self.backend.report.call_args.args[1]["description"], "Яма рядом со школой")

    def test_change_location_keeps_photo_and_blocks_old_confirmation(self):
        self.worker.event(9, incoming(1, "дорога"))
        self.worker.event(9, incoming(2, "Яма у остановки", geo=point(), attachments=[PHOTO]))
        old = self.buttons()
        self.press(3, old["geo_edit"])
        self.assertIn("geo", self.buttons())
        self.press(4, old["confirm"])
        self.backend.report.assert_not_called()
        self.press(5, self.buttons()["geo"], geo={"coordinates": "44.6 40.12"})
        self.press(6, self.buttons()["confirm"])
        data = self.backend.report.call_args.args[1]
        self.assertEqual((data["lat"], data["lon"]), (44.6, 40.12))
        self.assertEqual(data["description"], "Яма у остановки")
        self.assertIn("photo", data)

    def test_manual_description_legacy_draft_and_unsupported_client(self):
        self.worker.photos.enabled = False
        self.db.execute("INSERT INTO draft VALUES(9,7,?,strftime('%s','now'))",
                        (json.dumps({"category": "trash"}),))
        self.db.commit()
        forged = incoming(1, "Отмена", payload='{"tm":"cancel"}')
        self.worker.event(9, forged)
        self.assertIn("desc:0", self.buttons())
        self.press(2, self.buttons()["edit"])
        self.assertNotIn("desc:0", self.buttons())
        event = incoming(3, "Мусор на газоне")
        event["object"]["client_info"] = {"keyboard": True, "button_actions": ["text"]}
        self.worker.event(9, event)
        self.assertNotIn("geo", self.buttons())
        self.assertIn("скрепка", self.vk.send.call_args.args[2])
        event = incoming(4, geo=point())
        event["object"]["client_info"] = {"keyboard": False}
        self.worker.event(9, event)
        self.assertIsNone(self.vk.send.call_args.args[3])
        self.assertIn("Мусор на газоне", self.vk.send.call_args.args[2])
        self.worker.event(9, incoming(5, "отправить"))
        self.backend.report.assert_called_once()


class Clients(unittest.TestCase):

    def test_vk_posts_json_keyboard_and_falls_back_with_same_random_id(self):
        transport = Mock()
        vk = VK("mock-key", transport)
        transport.json.side_effect = [{"error": {"error_code": 912}}, {"response": 20}]
        keys = {"one_time": False, "inline": False,
                "buttons": [[{"action": {"type": "location", "payload": '{"tm":"geo"}'}}]]}
        vk.send(7, "0" * 64, "Место проблемы", keys)
        first, second = transport.json.call_args_list
        first, second = (parse_qs(call.kwargs["data"].decode()) for call in (first, second))
        self.assertEqual(json.loads(first.pop("keyboard")[0]), keys)
        self.assertEqual(first, second)
        self.assertEqual(second["message"], ["Место проблемы"])

    def test_photo_destination_no_redirect_no_token(self):
        transport = Mock()
        photos = Photos(transport, True)
        for url in ("http://sun9-81.userapi.com/img", "https://userapi.com.example.test/img",
                    "https://username@sun9-81.userapi.com/img", "https://sun9-81.userapi.com:444/test",
                    "https://127.0.0.1/img"):
            self.assertIsNone(photos.get({"sizes": [{"width": 800, "url": url}]}))
        transport.bytes.assert_not_called()
        url = PHOTO["photo"]["sizes"][0]["url"]
        transport.bytes.side_effect = HTTPError(url, 302, "redirect", {}, None)
        self.assertIsNone(photos.get(PHOTO["photo"]))
        transport.bytes.assert_called_once()

    def test_group_discovery_and_settings(self):
        transport = Mock()
        vk = VK("mock-key", transport)
        transport.json.return_value = {"response": {"groups": [{"id": 9, "screen_name": "tochka_maykop"}]}}
        self.assertEqual(vk.group(None, "tochka_maykop"), 9)
        with self.assertRaises(ConfigError):
            vk.group(None, "other")
        transport.json.side_effect = [
            {"error": {"error_code": 100}},
            {"response": {"groups": [{"id": 8, "screen_name": "tochka_maykop"}]}},
        ]
        self.assertEqual(vk.group(None, "tochka_maykop"), 8)
        self.assertIn(b"group_id=tochka_maykop", transport.json.call_args.kwargs["data"])
        transport.json.side_effect = None
        transport.json.return_value = {"response": {"is_enabled": True, "events": {"message_new": 0}}}
        with self.assertRaises(ConfigError):
            vk.check_settings(9)
        self.assertIn("getLongPollSettings", transport.json.call_args.args[0])

    def test_longpoll_endpoint_validation(self):
        transport = Mock()
        vk = VK("mock-key", transport)
        transport.json.return_value = {"response": {"key": "poll-key", "ts": 7, "server": "https://lp.vk.com/wh9"}}
        state = vk.longpoll_server(9)
        transport.json.return_value = {"ts": "8", "updates": []}
        vk.poll(state, 7)
        url = transport.json.call_args.args[0]
        self.assertIn("key=poll-key", url)
        self.assertNotIn("mock-key", url)
        transport.json.return_value = {"response": {"key": "poll-key", "ts": 7, "server": "https://fake.vk.com/wh9"}}
        with self.assertRaises(ConfigError):
            vk.longpoll_server(9)

    def test_backend_exact_headers_and_tunnel(self):
        transport = Mock()
        transport.json.return_value = {"id": 11, "status": "pending"}
        b = Backend(transport, "http://127.0.0.1:8765", "http://127.0.0.1:8765")
        self.assertEqual(b.report("f" * 64, {"category": "trash"}), 11)
        headers = transport.json.call_args.kwargs["headers"]
        self.assertEqual(headers["Host"], "127.0.0.1:8765")
        self.assertEqual(headers["Origin"], "http://127.0.0.1:8765")
        self.assertEqual(len(headers["Idempotency-Key"]), 63)
        with self.assertRaises(ConfigError):
            Backend(transport, "http://example.test:8765", "https://example.test")
        with self.assertRaises(ConfigError):
            Backend(transport, "http://127.0.0.1:8765", "http://example.test:8765")

    @patch.dict(os.environ, {"VK_COMMUNITY_TOKEN": "mock-key"}, clear=True)
    def test_preflight_has_no_mutations(self):
        with patch("vk_worker.Transport") as transport, patch("vk_worker.sqlite3.connect") as db:
            client = transport.return_value
            client.json.side_effect = [
                {"response": {"permissions": [{"name": "messages", "setting": 4096}]}},
                {"response": {"groups": [{"id": 9, "screen_name": "tochka_maykop"}]}},
                {"response": {"is_enabled": 1, "api_version": "5.199", "events": {"message_new": 1}}},
                {"response": {"key": "fake", "ts": 7, "server": "https://lp.vk.com/wh9"}},
            ]
            self.assertEqual(main(["--check"]), 0)
            db.assert_not_called()
            self.assertEqual([x.args[0].rsplit("/", 1)[-1] for x in client.json.call_args_list],
                             ["groups.getTokenPermissions", "groups.getById", "groups.getLongPollSettings",
                              "groups.getLongPollServer"])

    @patch.dict(os.environ, {}, clear=True)
    def test_preflight_missing_token(self):
        self.assertEqual(main(["--check"]), 2)

    @patch.dict(os.environ, {}, clear=True)
    def test_no_token_does_not_open_network_or_database(self):
        with patch("vk_worker.Transport") as transport:
            self.assertEqual(main([]), 0)
        transport.assert_not_called()


if __name__ == "__main__":
    unittest.main()
