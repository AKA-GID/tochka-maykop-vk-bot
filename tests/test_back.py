import json
import unittest

from tests.fixtures import PHOTO, WorkerCase, incoming, point


class BackNavigation(WorkerCase):
    def draft(self):
        row = self.db.execute("SELECT state FROM draft WHERE g=9 AND peer=7").fetchone()
        self.assertIsNotNone(row)
        state = json.loads(row[0])
        return {key: state[key] for key in ("category", "description", "lat", "lon", "photo")}

    # Команда пока перезаписывает описание. Удалить декоратор после исправления.
    @unittest.expectedFailure
    def test_back_preserves_report_fields(self):
        self.worker.event(9, incoming(1, "яма"))
        self.worker.event(9, incoming(2, "Яма у школы", geo=point(), attachments=[PHOTO]))
        before = self.draft()
        self.worker.event(9, incoming(3, "Назад"))
        self.backend.report.assert_not_called()
        self.assertEqual(self.draft(), before)


if __name__ == "__main__":
    unittest.main()
