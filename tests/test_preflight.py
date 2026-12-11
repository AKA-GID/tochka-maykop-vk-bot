import os
import unittest
from unittest.mock import patch

from vk_worker import main

class Preflight(unittest.TestCase):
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
