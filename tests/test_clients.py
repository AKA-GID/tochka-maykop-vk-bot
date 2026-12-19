import json
import unittest
from unittest.mock import Mock
from urllib.error import HTTPError
from urllib.parse import parse_qs

from vk_worker import Backend, ConfigError, Photos, VK

from .fixtures import PHOTO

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

    def test_unavailable_vk_photo_keeps_moderator_keyboard(self):
        transport = Mock()
        vk = VK("mock-key", transport)
        transport.json.side_effect = [{"error": {"error_code": 15}}, {"response": 20}]
        vk.send(11, "1" * 64, "Заявка", {"buttons": []}, attachment="photo7_51_fixture")
        first, second = (parse_qs(call.kwargs["data"].decode()) for call in transport.json.call_args_list)
        self.assertEqual(first["attachment"], ["photo7_51_fixture"])
        self.assertNotIn("attachment", second)
        self.assertIn("Фото недоступно", second["message"][0])
        self.assertEqual(first["keyboard"], second["keyboard"])
        self.assertEqual(first["random_id"], second["random_id"])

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
        self.addCleanup(transport.bytes.side_effect.close)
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
        self.assertEqual(b.report("f" * 64, {"category": "trash"}), (11, "pending"))
        headers = transport.json.call_args.kwargs["headers"]
        self.assertEqual(headers["Host"], "127.0.0.1:8765")
        self.assertEqual(headers["Origin"], "http://127.0.0.1:8765")
        self.assertEqual(len(headers["Idempotency-Key"]), 63)
        with self.assertRaises(ConfigError):
            Backend(transport, "http://example.test:8765", "https://example.test")
        with self.assertRaises(ConfigError):
            Backend(transport, "http://127.0.0.1:8765", "http://example.test:8765")
