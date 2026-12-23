import json
import os
import unittest
from pathlib import Path

from helpers import FakeRunner, StateDirMixin, fail, git, make_repo, ok


def handler_ok(argv):
    if argv[:2] == ["herdr-app", "do"] and argv[2] == "space.new":
        return ok(json.dumps({"space": "sp1"}))
    if argv[:2] == ["herdr-app", "do"]:
        return ok("{}")
    if argv[:2] == ["hc", "run"]:
        return ok(json.dumps({"address": "t9", "first_message": {"sent": True}}))
    return None


class NewTests(StateDirMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self._old_hc = os.environ.get("HC_TERMINAL_ID")
        os.environ["HC_TERMINAL_ID"] = "t-test"
        self.repo = make_repo(self.tmp, "demo-app")
        self.job = self.tmp / "job.md"
        self.job.write_text("PM 요청 원문\n- 할 것: x")

    def tearDown(self):
        if self._old_hc is None:
            os.environ.pop("HC_TERMINAL_ID", None)
        else:
            os.environ["HC_TERMINAL_ID"] = self._old_hc
        super().tearDown()

    def new(self, runner, kind="fix", slug="folder-refs", extra=()):
        return self.task.main(["new", kind, slug, "--title", "폴더 이동 참조", "--file", str(self.job),
                               "--repo", str(self.repo), *extra], runner)

    def wt(self, i):
        return self.repo / ".claude" / "worktrees" / f"task-{i}"

    def test_new_creates_worktree_and_state(self):
        main_before = git(self.repo, "rev-parse", "main").stdout.strip()
        r = FakeRunner(handler_ok)
        self.assertEqual(self.new(r), 0)
        i = "demo-" + self.task.datetime.date.today().strftime("%m%d") + "-folder-refs"
        wt = self.wt(i)
        self.assertTrue(wt.is_dir())
        self.assertEqual(git(wt, "branch", "--show-current").stdout.strip(), f"task/{i}")
        self.assertEqual(git(wt, "rev-parse", "HEAD").stdout.strip(), main_before)
        s = self.task.load(i)
        self.assertEqual(s["stage"], "구현")
        self.assertEqual((s["space"], s["terminal"], s["owner"]), ("sp1", "t9", "t-test"))
        self.assertEqual(s["base"], main_before)
        self.assertEqual(s["worktree"], str(wt))
        self.assertEqual(s["branch"], f"task/{i}")
        self.assertEqual(s["kind"], "fix")

    def test_new_feature_starts_at_interview(self):
        r = FakeRunner(handler_ok)
        self.assertEqual(self.new(r, kind="feature", slug="feat"), 0)
        self.assertEqual(self.task.list_states()[0]["stage"], "인터뷰")
        hc = [c for c in r.calls if c[:2] == ["hc", "run"]][0]
        self.assertIn("task-feature", hc)
        self.assertIn("task.stage=인터뷰", hc)

    def test_new_hc_argv(self):
        r = FakeRunner(handler_ok)
        self.new(r)
        i = self.task.list_states()[0]["id"]
        hc = [c for c in r.calls if c[:2] == ["hc", "run"]][0]
        for flag in ("--bg", "--outlive-parent"):
            self.assertIn(flag, hc)
        pairs = list(zip(hc, hc[1:]))
        self.assertIn(("--name", i), pairs)
        self.assertIn(("--cwd", str(self.wt(i))), pairs)
        self.assertIn(("--label", "herdr.space=sp1"), pairs)
        self.assertIn(("--label", f"task.id={i}"), pairs)
        self.assertIn(("--label", "task.stage=구현"), pairs)
        self.assertIn("task-fix", hc)
        self.assertTrue(hc[-1].startswith(self.job.read_text() + f"\n\n작업 id: {i}"))
        self.assertIn(f'보고: task report {i} "<한 줄>"', hc[-1])
        self.assertIn(f"단계: task stage {i} <단계>", hc[-1])

    def test_template_override_env(self):
        os.environ["TASK_TEMPLATE_FIX"] = "task-fake"
        try:
            r = FakeRunner(handler_ok)
            self.assertEqual(self.new(r), 0)
        finally:
            os.environ.pop("TASK_TEMPLATE_FIX", None)
        hc = [c for c in r.calls if c[:2] == ["hc", "run"]][0]
        self.assertIn("task-fake", hc)
        self.assertNotIn("task-fix", hc)

    def test_new_space_command(self):
        r = FakeRunner(handler_ok)
        self.new(r)
        i = self.task.list_states()[0]["id"]
        sp = [c for c in r.calls if c[:3] == ["herdr-app", "do", "space.new"]][0]
        pairs = list(zip(sp, sp[1:]))
        self.assertIn(("--folder", str(self.wt(i))), pairs)
        self.assertIn(("--focus", "false"), pairs)

    def test_new_refuses_dirty_or_not_main(self):
        (self.repo / "a.txt").write_text("changed\n")
        r = FakeRunner(handler_ok)
        self.assertNotEqual(self.new(r), 0)
        self.assertEqual(self.task.list_states(), [])
        self.assertFalse((self.repo / ".claude").exists())
        git(self.repo, "checkout", "-q", "--", "a.txt")
        git(self.repo, "checkout", "-q", "-b", "other")
        self.assertNotEqual(self.new(r), 0)
        self.assertEqual(self.task.list_states(), [])
        self.assertFalse((self.repo / ".claude").exists())
        self.assertEqual(r.calls, [])

    def test_untracked_under_worktrees_is_clean(self):
        junk = self.repo / ".claude" / "worktrees" / "other" / "f.txt"
        junk.parent.mkdir(parents=True)
        junk.write_text("x")
        r = FakeRunner(handler_ok)
        self.assertEqual(self.new(r), 0)

    def test_new_refuses_existing_id(self):
        r = FakeRunner(handler_ok)
        self.assertEqual(self.new(r), 0)
        self.assertNotEqual(self.new(r), 0)
        self.assertEqual(len(self.task.list_states()), 1)

    def test_new_runs_setup_hook(self):
        d = self.repo / ".task"
        d.mkdir()
        hook = d / "setup.sh"
        hook.write_text('#!/bin/sh\necho "$1|$2" > "$2/hook-ran.txt"\n')
        hook.chmod(0o755)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "hook")
        r = FakeRunner(handler_ok)
        self.assertEqual(self.new(r), 0)
        i = self.task.list_states()[0]["id"]
        self.assertEqual((self.wt(i) / "hook-ran.txt").read_text().strip(),
                         f"{self.repo}|{self.wt(i)}")

    def test_setup_hook_fallback_order(self):
        for name in (".plane", ".huly"):
            d = self.repo / name
            d.mkdir()
            h = d / "worktree-setup.sh"
            h.write_text(f'#!/bin/sh\necho {name} > "$2/which.txt"\n')
            h.chmod(0o755)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "hooks")
        self.assertEqual(self.new(FakeRunner(handler_ok)), 0)
        i = self.task.list_states()[0]["id"]
        self.assertEqual((self.wt(i) / "which.txt").read_text().strip(), ".huly")

    def test_new_rolls_back_on_hc_failure(self):
        def h(argv):
            if argv[:2] == ["hc", "run"]:
                return fail("no template")
            return handler_ok(argv)
        r = FakeRunner(h)
        self.assertNotEqual(self.new(r), 0)
        i = "demo-" + self.task.datetime.date.today().strftime("%m%d") + "-folder-refs"
        self.assertFalse(self.wt(i).exists())
        self.assertEqual(git(self.repo, "branch", "--list", f"task/{i}").stdout.strip(), "")
        self.assertEqual(self.task.list_states(), [])
        closes = [c for c in r.calls if c[:3] == ["herdr-app", "do", "space.close"]]
        self.assertEqual(len(closes), 1)
        self.assertIn("sp1", closes[0])

    def test_new_item_recorded(self):
        self.assertEqual(self.new(FakeRunner(handler_ok), extra=["--item", "ORA-12"]), 0)
        self.assertEqual(self.task.list_states()[0]["item"], "ORA-12")


if __name__ == "__main__":
    unittest.main()
