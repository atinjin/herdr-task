import datetime
import re
import unittest
from pathlib import Path

from helpers import StateDirMixin

D = datetime.date(2026, 11, 22)


class StateTests(StateDirMixin, unittest.TestCase):
    def test_make_id_basic(self):
        self.assertEqual(self.task.make_id(Path("/x/demo-app"), "folder-refs", D),
                         "demo-1122-folder-refs")

    def test_make_id_non_ascii(self):
        i = self.task.make_id(Path("/x/특송-repo"), "a", D)
        self.assertRegex(i, r"[a-z0-9_-]{1,32}")
        self.assertTrue(re.fullmatch(r"[a-z0-9_-]{1,32}", i))
        i2 = self.task.make_id(Path("/x/verylongrepositoryname"), "a-very-long-slug-name", D)
        self.assertLessEqual(len(i2), 32)
        self.assertTrue(re.fullmatch(r"[a-z0-9_-]{1,32}", i2))

    def test_make_id_rejects_bad_slug(self):
        for bad in ["", "Folder", "한글", "-x", "a b", "a" * 22]:
            with self.assertRaises(ValueError, msg=bad):
                self.task.make_id(Path("/x/r"), bad, D)

    def test_roundtrip(self):
        s = {"id": "r-1122-a", "title": "제목", "stage": "구현", "history": [["구현", "t"]]}
        self.task.save(s)
        self.assertEqual(self.task.load("r-1122-a"), s)

    def test_list_states_excludes_archive_in_creation_order(self):
        self.task.save({"id": "b", "created": "2026-11-22T10:00:00"})
        self.task.save({"id": "a", "created": "2026-11-22T11:00:00"})
        self.task.save({"id": "c", "created": "2026-11-22T09:00:00"})
        self.task.archive("c", [])
        self.assertEqual([s["id"] for s in self.task.list_states()], ["b", "a"])

    def test_set_stage_rejects_unknown(self):
        s = {"id": "x", "stage": "구현", "history": []}
        with self.assertRaises(ValueError):
            self.task.set_stage(s, "없는단계", "t")
        self.task.set_stage(s, "검토 대기", "t1")
        self.assertEqual(s["stage"], "검토 대기")
        self.assertEqual(s["history"], [["검토 대기", "t1"]])

    def test_archive_moves_files(self):
        self.task.save({"id": "x"})
        f = self.tmp / "report.md"
        f.write_text("hi")
        dest = self.task.archive("x", [f])
        self.assertEqual((dest / "report.md").read_text(), "hi")
        self.assertTrue((dest / "x.json").exists())
        self.assertFalse((self.task.state_dir() / "x.json").exists())
        self.assertFalse(f.exists())


if __name__ == "__main__":
    unittest.main()
