import json

from vk_worker import Backend, Temporary

from .fixtures import WorkerCase, incoming, point


class Moderation(WorkerCase):
    def setUp(self):
        super().setUp()
        self.worker.backend = Backend(self.transport, "http://127.0.0.1:8765", "https://example.org")
        self.worker.photos.enabled = False
        self.worker.event(9, incoming(1, "яма"))
        self.worker.event(9, incoming(2, "У школы", geo=point()))
        self.submit = incoming(3, "отправить")

    def check_status(self, status, expected):
        self.transport.json.return_value = {"id": 31, "status": status}
        self.assertTrue(self.worker.event(9, self.submit))
        message = self.vk.send.call_args.args[2]
        self.assertIn("Заявка №31 " + expected, message)
        if status != "pending":
            self.assertNotIn("передана на проверку", message)
        self.assertFalse(self.worker.event(9, self.submit))
        self.transport.json.assert_called_once()
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM draft").fetchone()[0], 0)

    def test_pending_sends_only_report_fields(self):
        self.check_status("pending", "передана на проверку модератору")
        call = self.transport.json.call_args
        self.assertEqual(call.args[0], "http://127.0.0.1:8765/api/reports")
        self.assertEqual(json.loads(call.kwargs["data"]),
                         dict(category="roads", description="У школы", lat=44.6084, lon=40.1))

    def test_rejected(self):
        self.check_status("rejected", "отклонена")

    def test_approved(self):
        self.check_status("approved", "одобрена")

    def test_unpublished(self):
        self.check_status("unpublished", "снята с публикации")

    def test_invalid_response_preserves_draft_and_allows_retry(self):
        for result in (None, {}, {"id": 31, "status": "unknown"}, {"id": 0, "status": "pending"}):
            self.transport.json.return_value = result
            with self.assertRaises(Temporary):
                self.worker.event(9, self.submit)
            self.assertEqual(self.db.execute("SELECT COUNT(*) FROM draft").fetchone()[0], 1)
        self.transport.json.reset_mock()
        self.check_status("pending", "передана на проверку")

    def test_retry_after_vk_failure_reuses_key_and_displays_current_status(self):
        self.transport.json.side_effect = [{"id": 31, "status": s} for s in ("pending", "rejected")]
        self.vk.send.side_effect = [Temporary(), None]
        with self.assertRaises(Temporary):
            self.worker.event(9, self.submit)
        self.worker.event(9, self.submit)
        first, second = self.transport.json.call_args_list
        self.assertTrue(first.kwargs["headers"]["Idempotency-Key"].startswith("vk:"))
        self.assertEqual(first, second)
        self.assertIn("отклонена", self.vk.send.call_args.args[2])
