import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

import nihon as app

BASE = Path(__file__).resolve().parent
LESSONS = list(app.builtins())
CARDS = [c for lesson in LESSONS for c in lesson.cards]


class TrainerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.path = self.home / ".void_nihon_v2.json"

    def test_animation(self):
        self.assertNotEqual(app.tree_frame(0), app.tree_frame(1))
        for frame in range(54):
            self.assertEqual([app.width(r) for r in app.tree_frame(frame)], [26]*7)

    def test_preferences(self):
        self.assertEqual(app.preferences(self.path), ("Sakura", True))
        for theme in app.THEMES:
            app.write_data(self.path, {"theme": theme, "motion": False})
            self.assertEqual(app.preferences(self.path), (theme, False))

    def test_content(self):
        self.assertEqual(len(LESSONS), 150)
        self.assertEqual(len(CARDS), 643)
        self.assertEqual(len(set(c.key for c in CARDS)), 643)
        self.assertEqual(sum(not c.meaning for c in CARDS), 166)
        for c in CARDS:
            self.assertTrue(app.accepts(c, c.reading))
            self.assertFalse(app.accepts(c, "?"))

    def test_answers(self):
        self.assertTrue(app.accepts(CARDS[3], " ARIGATŌ! "))
        self.assertTrue(app.accepts(CARDS[12], "mizu wo kudasai"))
        self.assertTrue(app.accepts(CARDS[12], "みずをください"))
        self.assertFalse(app.accepts(CARDS[3], "arigato"))
        self.assertTrue(app.accepts(app.Card("コード", "koodo", "Код"), "kōdo"))

    def test_options(self):
        for lesson in LESSONS:
            for card in lesson.cards:
                labels, answer = app.options(card, lesson.cards, CARDS)
                self.assertEqual(len(set(labels)), 4)
                self.assertEqual(labels[int(answer)-1], card.meaning or card.reading)

    def test_schedule(self):
        day = date(2026, 1, 31)
        r = app.advance(app.Record(), True, day)
        self.assertEqual(r.due, "2026-02-01")
        r = app.advance(r, True, day)
        self.assertEqual(r.due, "2026-02-03")
        r = app.advance(r, False, day)
        self.assertEqual(r, app.Record(3, 2, 0, "2026-01-31"))

    def test_priority(self):
        a, b, c = CARDS[:3]
        stats = {a.key: app.Record(1, 1, 1, "2999-01-01"), b.key: app.Record(1)}
        self.assertEqual(app.choose([a,b,c], stats, 3), [b,c,a])

    def test_migration(self):
        old = self.home / ".nihon_legacy.json"
        raw = json.dumps({"こんにちは  ·  konnichiwa  ·  Здравствуйте": [4, 3, 2]})
        old.write_text(raw, encoding="utf8")
        records = app.load(self.path, CARDS)
        self.assertEqual(records[CARDS[0].key], app.Record(4, 3, 2))
        app.save(self.path, records)
        self.assertEqual(records, app.load(self.path, CARDS))
        self.assertEqual(old.read_text(encoding="utf8"), raw)

    def test_corruption(self):
        self.path.write_text("{", encoding="utf8")
        with self.assertRaises(ValueError):
            app.load(self.path, CARDS)
        self.assertEqual(self.path.read_text(), "{")

    def test_custom(self):
        lessons = LESSONS.copy()
        app.add_custom(lessons, BASE / "example.txt")
        self.assertEqual(len(lessons[-1].cards), 4)
        with self.assertRaises(ValueError):
            app.add_custom(lessons, BASE / "example.txt")

    def test_kanji_readings(self):
        for c in CARDS:
            if any("一" <= ch <= "龥" for ch in c.jp):
                self.assertTrue(app.accepts(c, app.READINGS[c.jp]))

    def test_dialogue_133(self):
        from unittest.mock import patch
        lesson = LESSONS[132]
        self.assertEqual(lesson.cards[1].jp, "おおさかからきました")
        with patch("builtins.print"), patch("builtins.input", return_value="0"):
            self.assertFalse(app.view_lesson(133, lesson))

    def test_n5(self):
        rows = app.CHECK.splitlines()
        self.assertEqual(len(rows), 20)
        for row in rows:
            question, answer, b, c, d, reason = row.split("|")
            self.assertEqual(len({answer, b, c, d}), 4)
            self.assertTrue(question and reason)

    def test_lesson_menu(self):
        from unittest.mock import patch
        with patch("builtins.print"), patch("builtins.input", side_effect=["+", "/", "Прощание", "150"]):
            self.assertEqual(app.select_lesson(LESSONS, {}), 150)

    def test_dialogues(self):
        from unittest.mock import patch
        for lesson in LESSONS[130:]:
            self.assertEqual(len(lesson.cards), 3)
            with patch("builtins.print"), patch("builtins.input", return_value=""):
                self.assertTrue(app.view_lesson(131, lesson))

    def test_overlap(self):
        lessons = LESSONS.copy()
        file = self.home / "words.txt"
        file.write_text("Питомцы|ねこ|neko|кошка", encoding="utf8")
        app.add_custom(lessons, file)
        self.assertIn(lessons[-1].cards[0].key, [c.key for c in CARDS])

    def test_cli(self):
        def launch(keys):
            return subprocess.run(
                [sys.executable, str(BASE / "nihon.py"), "--limit", "1"],
                input=keys, capture_output=True, encoding="utf8", check=True, timeout=5,
                env=dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home),
                         PYTHONUTF8="1")).stdout
        self.assertIn("На повтор", launch("1\n1\n2\n1\n?\n\n0\n"))
        self.assertIn("Ошибки 1", launch("0\n"))


if __name__ == "__main__":
    unittest.main()
