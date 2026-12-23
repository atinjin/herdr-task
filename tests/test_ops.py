import json
import os
import unittest
from pathlib import Path

from helpers import FakeRunner, TaskEnvMixin, git, handler_ok, ok


def live(*terms):
    return ok(json.dumps({"hidden_finished": 0, "terminals": list(terms)}))


class OpsTests(TaskEnvMixin, unittest.TestCase):
    def test_stage_sets_label(self):
        s = self.create()
        r = FakeRunner(handler_ok)
        self.assertEqual(self.task.main(["stage", s["id"], "수정 중"], r), 0)
        self.assertEqual(self.task.load(s["id"])["stage"], "수정 중")
        self.assertIn(["hc", "label", s["terminal"], "task.stage=수정 중"], r.calls)

    def test_plan_sets_path(self):
        s = self.create(kind="feature")
        wt = Path(s["worktree"])
        (wt / "docs").mkdir(exist_ok=True)
        (wt / "docs" / "계획.md").write_text("# 계획\n", encoding="utf-8")
        self.assertEqual(self.task.main(["plan", s["id"], "docs/계획.md"], FakeRunner(handler_ok)), 0)
        self.assertEqual(self.task.load(s["id"])["plan"], str(wt / "docs" / "계획.md"))

    def test_plan_rejects_missing_or_outside(self):
        s = self.create(kind="feature")
        self.assertNotEqual(self.task.main(["plan", s["id"], "docs/없음.md"], FakeRunner(handler_ok)), 0)
        outside = self.tmp / "밖.md"
        outside.write_text("x", encoding="utf-8")
        self.assertNotEqual(self.task.main(["plan", s["id"], str(outside)], FakeRunner(handler_ok)), 0)
        self.assertIsNone(self.task.load(s["id"])["plan"])

    def test_stage_rejects_unknown(self):
        s = self.create()
        self.assertNotEqual(self.task.main(["stage", s["id"], "엉뚱"], FakeRunner(handler_ok)), 0)
        self.assertEqual(self.task.load(s["id"])["stage"], "구현")

    def test_report_sends_to_owner(self):
        s = self.create()

        def h(argv):
            if argv[:2] == ["hc", "get"]:
                return ok(json.dumps({"status": "idle"}))
            return handler_ok(argv)
        r = FakeRunner(h)
        self.assertEqual(self.task.main(["report", s["id"], "가짜 완료", "--restart"], r), 0)
        st = self.task.load(s["id"])
        self.assertEqual(st["stage"], "검토 대기")
        self.assertTrue(st["needs_restart"])
        sends = [c for c in r.calls if c[:2] == ["hc", "send"]]
        self.assertEqual(len(sends), 1)
        self.assertEqual(sends[0][2], "t-test")
        self.assertIn(f"[task {s['id']}] 넘김: 가짜 완료", sends[0][3])
        self.assertIn(st["report"], sends[0][3])

    def test_send_waits_while_blocked(self):
        s = self.create()
        states = iter(["blocked", "blocked", "idle"])

        def h(argv):
            if argv[:2] == ["hc", "get"]:
                return ok(json.dumps({"status": next(states)}))
            return handler_ok(argv)
        r = FakeRunner(h)
        self.assertEqual(self.task.main(["send", s["id"], "질문 답"], r), 0)
        self.assertEqual(len([c for c in r.calls if c[:2] == ["hc", "get"]]), 3)
        sends = [c for c in r.calls if c[:2] == ["hc", "send"]]
        self.assertEqual(sends, [["hc", "send", s["terminal"], "질문 답"]])

    def test_send_accepts_dict_status(self):
        r = FakeRunner(lambda a: ok(json.dumps({"status": {"state": "idle"}})) if a[:2] == ["hc", "get"] else ok("{}"))
        self.assertTrue(self.task.send_when_free(r, "t1", "x"))

    def test_send_gives_up(self):
        s = self.create()
        os.environ["TASK_POLL_SECONDS"] = "0.01"
        os.environ["TASK_MAX_WAIT_SECONDS"] = "0.05"
        try:
            def h(argv):
                if argv[:2] == ["hc", "get"]:
                    return ok(json.dumps({"status": "blocked"}))
                return handler_ok(argv)
            r = FakeRunner(h)
            self.assertNotEqual(self.task.main(["send", s["id"], "x"], r), 0)
            self.assertEqual([c for c in r.calls if c[:2] == ["hc", "send"]], [])
            self.assertFalse(self.task.send_when_free(r, "t1", "x", max_wait=0.03))
        finally:
            os.environ.pop("TASK_MAX_WAIT_SECONDS", None)

    def test_adopt_changes_owner(self):
        s = self.create()
        os.environ["HC_TERMINAL_ID"] = "t-other"
        self.assertEqual(self.task.main(["adopt", s["id"]], FakeRunner(handler_ok)), 0)
        self.assertEqual(self.task.load(s["id"])["owner"], "t-other")

    def test_overlap_same_file(self):
        a = self.create("job-a")
        b = self.create("job-b")
        for s in (a, b):
            (Path(s["worktree"]) / "a.txt").write_text("changed " + s["id"] + "\n")
        (Path(a["worktree"]) / "only-a.txt").write_text("x")
        r = FakeRunner(lambda argv: live({"address": a["terminal"], "status": "working"},
                                         {"address": b["terminal"], "status": "idle"})
                       if argv[:2] == ["hc", "ls"] else None)
        self.out.truncate(0), self.out.seek(0)
        self.assertEqual(self.task.main(["ls", "--json"], r), 0)
        views = {v["id"]: v for v in json.loads(self.out.getvalue())}
        self.assertEqual(views[a["id"]]["overlap"], ["a.txt"])
        self.assertEqual(views[b["id"]]["overlap"], ["a.txt"])
        self.assertEqual(views[a["id"]]["agent"], "working")

    def test_no_overlap_across_repos_or_closed(self):
        a = self.create("job-a")
        (Path(a["worktree"]) / "a.txt").write_text("x\n")
        views = self.task.task_view(a, {a["terminal"]: {"address": a["terminal"], "status": "idle"}})
        self.assertEqual(views["overlap"], [])

    def test_ls_marks_stopped(self):
        s = self.create()
        r = FakeRunner(lambda argv: live() if argv[:2] == ["hc", "ls"] else None)
        self.out.truncate(0), self.out.seek(0)
        self.assertEqual(self.task.main(["ls", "--json"], r), 0)
        v = json.loads(self.out.getvalue())[0]
        self.assertEqual((v["stage"], v["agent"]), ("중단됨", "gone"))
        self.assertEqual(v["recorded_stage"], "구현")
        st = self.task.load(s["id"])
        st["stage"] = "병합됨"
        self.task.save(st)
        self.out.truncate(0), self.out.seek(0)
        self.task.main(["ls", "--json"], r)
        self.assertEqual(json.loads(self.out.getvalue())[0]["stage"], "병합됨")

    def test_view_counts(self):
        s = self.create()
        wt = Path(s["worktree"])
        (wt / "new.txt").write_text("n")
        (wt / ".task").mkdir()
        (wt / ".task" / "report.md").write_text("r")
        git(wt, "add", "new.txt")
        git(wt, "commit", "-qm", "c")
        (wt / "dirty.txt").write_text("d")
        (self.repo / "m.txt").write_text("m")
        git(self.repo, "add", "m.txt")
        git(self.repo, "commit", "-qm", "m")
        v = self.task.task_view(s, {s["terminal"]: {"address": s["terminal"], "status": "blocked"}})
        self.assertEqual((v["ahead"], v["behind"], v["dirty"], v["agent"]), (1, 1, 1, "blocked"))
        self.assertEqual(v["stage"], "구현")

    def test_wait_prints_change(self):
        s = self.create()
        lss = iter([live({"address": s["terminal"], "status": "working"}),
                    live({"address": s["terminal"], "status": "done"})])

        def h(argv):
            if argv[:2] == ["hc", "ls"]:
                return next(lss)
            if argv[:2] == ["hc", "wait"]:
                return ok("{}")
            return None
        r = FakeRunner(h)
        self.assertEqual(self.task.main(["wait"], r), 0)
        self.assertIn(f"{s['id']} {s['title']}: working → done", self.out.getvalue())
        wait = [c for c in r.calls if c[:2] == ["hc", "wait"]][0]
        for part in ("--children", "any", "--json", "--timeout", "600"):
            self.assertIn(part, wait)

    def test_wait_ignores_other_owners(self):
        s = self.create()
        st = self.task.load(s["id"])
        st["owner"] = "t-other2"
        self.task.save(st)
        lss = iter([live({"address": s["terminal"], "status": "working"}),
                    live({"address": s["terminal"], "status": "done"})])

        def h(argv):
            if argv[:2] == ["hc", "ls"]:
                return next(lss)
            return ok("{}") if argv[:2] == ["hc", "wait"] else None
        # 내 작업이 아니면 변화가 있어도 끝나지 않고 다시 기다린다(시험은 ls가 바닥나 StopIteration)
        with self.assertRaises(StopIteration):
            self.task.main(["wait"], FakeRunner(h))
        self.assertNotIn("working → done", self.out.getvalue())


if __name__ == "__main__":
    unittest.main()
