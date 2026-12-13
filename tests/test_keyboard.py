import json

from .fixtures import PHOTO, WorkerCase, incoming, point

class Keyboard(WorkerCase):
    def test_text_command_ignores_question_and_exclamation_marks(self):
        self.worker.event(9, incoming(1, "НАЧАТЬ?!"))
        self.assertIn("cat:roads", self.buttons())
        self.worker.event(9, incoming(2, "отмена?!"))
        self.assertIn("start", self.buttons())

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

    def test_back_through_all_steps_then_resume(self):
        self.worker.event(9, incoming(1, "яма"))
        self.worker.event(9, incoming(2, "У школы", geo=point(), attachments=[PHOTO]))
        old = self.buttons()["confirm"]
        for event, expected in enumerate(("photo_skip", "geo", "desc:0", "cat:roads"), 3):
            self.press(event, self.buttons()["back"])
            self.assertIn(expected, self.buttons())
            self.assertNotIn("confirm", self.buttons())
        self.press(7, old)
        self.worker.event(9, incoming(8, "отправить"))
        self.backend.report.assert_not_called()
        self.press(9, self.buttons()["resume"])
        self.press(10, self.buttons()["confirm"])
        data = self.backend.report.call_args.args[1]
        self.assertEqual(data["description"], "У школы")
        self.assertIn("photo", data)
        self.assertNotIn("editing", data)

    def test_back_without_photos_changes_only_location(self):
        self.worker.photos.enabled = False
        for e in (incoming(1, "яма"), incoming(2, "У школы", geo=point()), incoming(3, " НАЗАД! ")):
            self.worker.event(9, e)
        self.press(4, self.buttons()["geo"], geo={"coordinates": "44.6 40.12"})
        self.press(5, self.buttons()["confirm"])
        self.assertEqual(self.backend.report.call_args.args[1],
                         dict(category="roads", description="У школы", lat=44.6, lon=40.12))

    def test_back_from_manual_input_restores_presets(self):
        self.worker.event(9, incoming(1, "яма"))
        self.press(2, self.buttons()["edit"])
        self.press(3, self.buttons()["back"])
        self.assertIn("desc:0", self.buttons())
        self.assertNotIn("cat:roads", self.buttons())

    def test_back_then_edit_description(self):
        self.worker.event(9, incoming(1, "яма"))
        self.worker.event(9, incoming(2, "У школы"))
        self.worker.event(9, incoming(3, "/back"))
        self.press(4, self.buttons()["edit"])
        self.worker.event(9, incoming(5, "Рядом с парком"))
        self.assertIn("geo", self.buttons())
        self.worker.event(9, incoming(6, geo=point(), attachments=[PHOTO]))
        self.assertIn("Рядом с парком", self.vk.send.call_args.args[2])

    def test_duplicate_back_does_not_skip_steps(self):
        self.worker.event(9, incoming(1, "яма"))
        self.worker.event(9, incoming(2, "У школы", geo=point()))
        event = incoming(3, "назад")
        self.assertTrue(self.worker.event(9, event))
        self.assertFalse(self.worker.event(9, event))
        self.assertIn("geo", self.buttons())
        self.worker.event(9, incoming(4, "продолжить"))
        self.assertIn("photo_skip", self.buttons())

    def test_resume_after_invalid_location_keeps_original_point(self):
        self.worker.photos.enabled = False
        self.worker.event(9, incoming(1, "яма"))
        self.worker.event(9, incoming(2, "У школы", geo=point()))
        self.press(3, self.buttons()["geo_edit"])
        self.press(4, self.buttons()["geo"], geo={"coordinates": "91 20"})
        self.assertIn("Место не получено", self.vk.send.call_args.args[2])
        self.assertNotIn("confirm", self.buttons())
        self.press(5, self.buttons()["resume"])
        self.press(6, self.buttons()["confirm"])
        data = self.backend.report.call_args.args[1]
        self.assertEqual((data["lat"], data["lon"]), (44.6084, 40.1))
