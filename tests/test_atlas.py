import json
import threading
from urllib.request import urlopen

from maykop_vk.public import server
from maykop_vk.reports import moderator_ids, public_reports
from maykop_vk.transport import ConfigError, Temporary
from .atlas import ATTACHMENT, Dialog
from .fixtures import PHOTO, WorkerCase, incoming, point


class Atlas(WorkerCase):
    def setUp(self):
        super().setUp()
        self.chat = Dialog(self.db)

    def test_private_to_public(self):
        http = server(self.temp.name + "/worker.sqlite", 9, port=0)
        thread = threading.Thread(target=http.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(http.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(http.shutdown)

        def get():
            with urlopen(f"http://127.0.0.1:{http.server_port}/api/reports", timeout=3) as response:
                return json.load(response)

        c = self.chat
        c.send()
        c.press("Сообщить о проблеме")
        c.press("💡 Освещение")
        c.send("Телефон +7 999 123 4567", attachments=[ATTACHMENT])
        c.send("44.6084, 40.1")
        c.press("Сменить категорию")
        c.press("🛣️ Дороги")
        self.assertIn("Телефон", c.vk.send.call_args.args[2])
        self.assertEqual(get(), [])
        c.press("Отправить")
        self.assertIn("№1", c.vk.send.call_args.args[2])
        self.assertIn("На модерации", c.vk.send.call_args.args[2])
        self.assertFalse(c.worker.event(9, c.event))
        c.send("отправить")
        self.assertEqual(get(), [])
        c.send(peer=11)
        c.press("Модерация", 11)
        self.assertIn("В очереди: 1", c.vk.send.call_args.args[2])
        self.assertEqual(c.vk.send.call_args.kwargs["attachment"], "photo7_51_fixture")
        self.assertIn("Телефон", c.vk.send.call_args.args[2])
        approval = c.payload("Одобрить")
        c.press("Одобрить", 11)
        self.assertFalse(c.worker.event(9, c.event))
        c.send(peer=11, payload=approval)
        self.assertEqual(get(), [dict(id=1, category="roads", title="Проблема на карте",
                                      lat=44.6084, lon=40.1, status="approved")])
        self.assertEqual(public_reports(self.db, 10), [])
        self.assertEqual(self.db.execute("SELECT count(*) FROM decisions").fetchone()[0], 1)

    def test_authorization_and_stale_decisions(self):
        c = self.chat
        c.submit()
        c.send("Модерация", 11)
        approval = c.payload("Одобрить")
        edit = c.payload("Изменить категорию")
        c.send("Модерация", 12)
        reject = c.payload("Отклонить")
        for payload in [approval, edit, reject]:
            c.send(peer=7, payload=json.dumps(dict(json.loads(payload), from_id=11)))
            self.assertIn("Нет доступа", c.vk.send.call_args.args[2])
            self.assertFalse(c.worker.event(9, incoming(75, peer=2000000001, from_id=11, payload=payload)))
        c.send(peer=11, payload=edit)
        cat = c.payload("🌳 Деревья")
        c.send(peer=7, payload=cat)
        self.assertEqual(self.db.execute("SELECT count(*) FROM decisions").fetchone()[0], 0)
        c.send(peer=11, payload=cat)
        c.send(peer=12, payload=reject)
        self.assertEqual(c.worker.backend.queue()[1].category, "trees")
        current = c.payload("Отклонить")
        c.send("Модерация", 11)
        c.press("Одобрить", 11)
        c.send(peer=12, payload=current)
        self.assertEqual(public_reports(self.db, 9)[0]["category"], "trees")
        rows = self.db.execute("SELECT moderator,old_category,new_category,new_status,changed_at "
                               "FROM decisions ORDER BY version").fetchall()
        self.assertEqual([row[:4] for row in rows], [(11, "roads", "trees", "pending"),
                                                     (11, "trees", "trees", "approved")])
        self.assertTrue(all(row[4] for row in rows))

    def test_safe_title_change_requires_fresh_approval(self):
        c = self.chat
        c.submit(description="Личный текст")
        c.send("Модерация", 11)
        stale = c.payload("Одобрить")
        c.press("Название на карте", 11)
        c.press("Разбит тротуар", 11)
        c.send(peer=12, payload=stale)
        self.assertEqual(public_reports(self.db, 9), [])
        c.press("Одобрить", 12)
        self.assertEqual(public_reports(self.db, 9)[0]["title"], "Разбит тротуар")
        self.assertEqual(self.db.execute("SELECT new_title FROM decisions WHERE version=1").fetchone(),
                         ("Разбит тротуар",))

    def test_skip_clarify_reject(self):
        c = self.chat
        c.submit()
        c.submit("other")
        c.send("Модерация", 11)
        c.press("Следующая", 11)
        self.assertIn("В очереди: 2 · №2", c.vk.send.call_args.args[2])
        c.press("Уточнить", 11)
        c.press("Отклонить", 11)
        self.assertEqual(self.db.execute("SELECT status FROM reports ORDER BY id").fetchall(),
                         [("rejected",), ("clarification",)])
        self.assertEqual(public_reports(self.db, 9), [])

    def test_invalid_photo_and_location_retry(self):
        c = self.chat
        c.send("Другое")
        c.send(geo=point(), attachments=[PHOTO])
        self.assertIn("не удалось", c.vk.send.call_args.args[2])
        c.send("Отправить")
        self.assertEqual(c.worker.backend.queue()[0], 0)
        c.press("Без фото")
        c.press("Изменить место")
        c.send("55, 37")
        c.press("Отправить")
        self.assertIn("за пределами", c.vk.send.call_args.args[2])
        c.send(geo=point())
        c.vk.send.side_effect = [Temporary(), None]
        with self.assertRaises(Temporary):
            c.press("Отправить")
        self.assertEqual(c.worker.backend.queue()[0], 0)
        c.worker.event(9, c.event)
        self.assertEqual(c.worker.backend.queue()[0], 1)

    def test_configuration(self):
        self.assertEqual(moderator_ids(""), set())
        self.assertEqual(moderator_ids("11, 12"), {11, 12})
        for bad in ("0", "-2", "11,abc", "2000000001"):
            with self.assertRaises(ConfigError):
                moderator_ids(bad)
