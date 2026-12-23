import contextlib
import io
import json
import os
import socket
import subprocess
import unittest
from pathlib import Path

from helpers import FakeRunner, TaskEnvMixin, fail, git, handler_ok, ok


def live(*terms):
    return ok(json.dumps({"hidden_finished": 0, "terminals": list(terms)}))


class FinishTests(TaskEnvMixin, unittest.TestCase):
    def msg(self, text="기능 추가\n\n본문"):
        f = self.tmp / "msg.txt"
        f.write_text(text)
        return str(f)

    def runner(self):
        return FakeRunner(handler_ok)

    def merge(self, s, r=None, msg=None):
        return self.task.main(["merge", s["id"], "--message", msg or self.msg()], r or self.runner())

    def test_merge_happy_path(self):
        s = self.create()
        wt = Path(s["worktree"])
        (wt / "new.txt").write_text("hello\n")
        (wt / ".task").mkdir()
        (wt / ".task" / "report.md").write_text("보고")
        r = self.runner()
        self.assertEqual(self.merge(s, r), 0)
        self.assertEqual(git(self.repo, "log", "-1", "--format=%s").stdout.strip(), "기능 추가")
        self.assertTrue((self.repo / "new.txt").exists())
        self.assertNotIn(".task/report.md", git(self.repo, "ls-tree", "-r", "--name-only", "main").stdout)
        st = self.task.load(s["id"])
        self.assertEqual(st["stage"], "병합됨")
        self.assertEqual(st["merged_commit"], git(self.repo, "rev-parse", "main").stdout.strip())
        self.assertFalse([c for c in r.calls if "push" in c])

    def test_merge_prints_restart_notice(self):
        s = self.create()
        st = self.task.load(s["id"])
        st["needs_restart"] = True
        self.task.save(st)
        (Path(s["worktree"]) / "n.txt").write_text("x")
        self.assertEqual(self.merge(s), 0)
        self.assertIn("서버를 다시 켜야 합니다", self.out.getvalue())

    def test_merge_refuses_dirty_main(self):
        s = self.create()
        (Path(s["worktree"]) / "new.txt").write_text("x")
        (self.repo / "a.txt").write_text("dirty\n")
        main_before = git(self.repo, "rev-parse", "main").stdout.strip()
        branch_before = git(self.repo, "rev-parse", s["branch"]).stdout.strip()
        self.assertNotEqual(self.merge(s), 0)
        self.assertEqual(git(self.repo, "rev-parse", "main").stdout.strip(), main_before)
        self.assertEqual(git(self.repo, "rev-parse", s["branch"]).stdout.strip(), branch_before)
        self.assertEqual(self.task.load(s["id"])["stage"], "구현")

    def test_merge_aborts_on_conflict(self):
        s = self.create()
        (Path(s["worktree"]) / "a.txt").write_text("one\nWT\nthree\n")
        (self.repo / "a.txt").write_text("one\nMAIN\nthree\n")
        git(self.repo, "commit", "-qam", "main change")
        main_before = git(self.repo, "rev-parse", "main").stdout.strip()
        self.assertNotEqual(self.merge(s), 0)
        self.assertEqual(git(self.repo, "rev-parse", "main").stdout.strip(), main_before)
        status = git(Path(s["worktree"]), "status").stdout
        self.assertNotIn("rebase in progress", status)
        self.assertNotEqual(self.task.load(s["id"])["stage"], "병합됨")

    def test_close_refuses_unmerged(self):
        s = self.create()
        self.assertNotEqual(self.task.main(["close", s["id"]], self.runner()), 0)
        self.assertTrue(Path(s["worktree"]).exists())

    def test_close_abandon_keeps_patch(self):
        s = self.create()
        wt = Path(s["worktree"])
        (wt / "new.txt").write_text("hello\n")
        (wt / "a.txt").write_text("one\nCHANGED\nthree\n")
        r = self.runner()
        self.assertEqual(self.task.main(["close", s["id"], "--abandon"], r), 0)
        patch = self.task.state_dir() / "archive" / s["id"] / "work.patch"
        self.assertTrue(patch.exists())
        self.assertEqual(git(self.repo, "apply", "--check", str(patch)).returncode, 0)
        self.assertFalse(wt.exists())
        self.assertEqual(git(self.repo, "branch", "--list", s["branch"]).stdout.strip(), "")
        self.assertTrue((self.task.state_dir() / "archive" / s["id"] / f"{s['id']}.json").exists())
        self.assertEqual(self.task.list_states(), [])
        self.assertIn(["hc", "kill", s["terminal"]], r.calls)
        self.assertIn(["hc", "rm", s["terminal"]], r.calls)
        self.assertIn(["hc", "keep", s["terminal"], "--off"], r.calls)
        self.assertTrue([c for c in r.calls if c[:3] == ["herdr-app", "do", "space.close"]])

    def _with_origin(self):
        bare = self.tmp / "origin.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(bare)], check=True)
        git(self.repo, "remote", "add", "origin", str(bare))
        git(self.repo, "push", "-q", "origin", "main")
        return bare

    def test_close_merged_pushes_once(self):
        bare = self._with_origin()
        s = self.create()
        wt = Path(s["worktree"])
        (wt / "new.txt").write_text("x")
        (wt / ".task").mkdir()
        (wt / ".task" / "report.md").write_text("보고서")
        self.assertEqual(self.merge(s), 0)
        r = self.runner()
        self.assertEqual(self.task.main(["close", s["id"]], r), 0)
        self.assertEqual(len([c for c in r.calls if "push" in c]), 1)
        self.assertEqual(git(bare, "rev-parse", "main").stdout, git(self.repo, "rev-parse", "main").stdout)
        self.assertFalse(wt.exists())
        self.assertEqual(git(self.repo, "branch", "--list", s["branch"]).stdout.strip(), "")
        arch = self.task.state_dir() / "archive" / s["id"]
        self.assertEqual((arch / "report.md").read_text(), "보고서")
        self.assertEqual(json.loads((arch / f"{s['id']}.json").read_text())["stage"], "닫힘")
        r2 = self.runner()
        self.assertNotEqual(self.task.main(["close", s["id"]], r2), 0)
        self.assertFalse([c for c in r2.calls if "push" in c])

    def test_close_no_push(self):
        self._with_origin()
        s = self.create()
        (Path(s["worktree"]) / "new.txt").write_text("x")
        self.merge(s)
        r = self.runner()
        self.assertEqual(self.task.main(["close", s["id"], "--no-push"], r), 0)
        self.assertFalse([c for c in r.calls if "push" in c])

    def test_close_merged_with_uncommitted_stops(self):
        s = self.create()
        wt = Path(s["worktree"])
        (wt / "new.txt").write_text("x")
        self.merge(s)
        (wt / "late.txt").write_text("late")
        self.assertNotEqual(self.task.main(["close", s["id"], "--no-push"], self.runner()), 0)
        self.assertTrue(wt.exists())

    def test_test_cleans_port(self):
        s = self.create()
        wt = Path(s["worktree"])
        (wt / ".task").mkdir()
        script = wt / ".task" / "rerun.sh"
        script.write_text('#!/bin/bash\necho "$TASK_PORT $TASK_TMP" > .task/ran.txt\n'
                          'python3 -m http.server "$TASK_PORT" --bind 127.0.0.1 >/dev/null 2>&1 &\n'
                          'sleep 1\nexit 0\n')
        self.assertEqual(self.task.main(["test", s["id"]], self.runner()), 0)
        port, tmpdir = (wt / ".task" / "ran.txt").read_text().split()
        self.assertFalse(Path(tmpdir).exists())
        with socket.socket() as sk:
            sk.settimeout(0.5)
            self.assertNotEqual(sk.connect_ex(("127.0.0.1", int(port))), 0)

    def test_test_returns_exit_code(self):
        s = self.create()
        wt = Path(s["worktree"])
        (wt / ".task").mkdir()
        (wt / ".task" / "rerun.sh").write_text("#!/bin/bash\nexit 3\n")
        self.assertEqual(self.task.main(["test", s["id"]], self.runner()), 3)

    def test_test_survives_script_removing_task_tmp(self):
        # rerun.sh가 trap으로 TASK_TMP를 통째로 지워도 task test는 기록을 보이고 종료 코드를 돌려준다
        s = self.create()
        wt = Path(s["worktree"])
        (wt / ".task").mkdir()
        (wt / ".task" / "rerun.sh").write_text("#!/bin/bash\ntrap 'rm -rf \"$TASK_TMP\"' EXIT\necho 기록-줄-XYZ\nexit 4\n")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = self.task.main(["test", s["id"]], self.runner())
        self.assertEqual(rc, 4)
        self.assertIn("기록-줄-XYZ", buf.getvalue())

    def test_test_uses_shebang(self):
        # zsh 전용 문법(${pipestatus[1]})을 쓰는 스크립트: bash로 돌리면 set -u에서 멈춰 1이 된다
        s = self.create()
        wt = Path(s["worktree"])
        (wt / ".task").mkdir()
        (wt / ".task" / "rerun.sh").write_text("#!/bin/zsh\nset -u\ntrue | true\nexit $(( ${pipestatus[1]} + 5 ))\n")
        self.assertEqual(self.task.main(["test", s["id"]], self.runner()), 5)

    def test_test_without_shebang_uses_bash(self):
        s = self.create()
        wt = Path(s["worktree"])
        (wt / ".task").mkdir()
        (wt / ".task" / "rerun.sh").write_text('[ -n "$BASH_VERSION" ] && exit 7\nexit 1\n')
        self.assertEqual(self.task.main(["test", s["id"]], self.runner()), 7)

    def test_test_without_rerun_sh(self):
        s = self.create()
        self.assertNotEqual(self.task.main(["test", s["id"]], self.runner()), 0)

    def test_sync_ff_when_clean(self):
        s = self.create()
        (self.repo / "m.txt").write_text("m")
        git(self.repo, "add", "m.txt")
        git(self.repo, "commit", "-qm", "m")
        self.assertEqual(self.task.main(["sync", s["id"]], self.runner()), 0)
        self.assertTrue((Path(s["worktree"]) / "m.txt").exists())

    def test_sync_asks_session_when_dirty(self):
        s = self.create()
        (Path(s["worktree"]) / "wip.txt").write_text("w")
        r = self.runner()
        self.assertEqual(self.task.main(["sync", s["id"]], r), 0)
        sends = [c for c in r.calls if c[:2] == ["hc", "send"]]
        self.assertEqual(len(sends), 1)
        self.assertEqual(sends[0][2], s["terminal"])
        self.assertIn("main", sends[0][3])

    def test_review_prints_summary(self):
        s = self.create()
        wt = Path(s["worktree"])
        (wt / ".task").mkdir()
        (wt / ".task" / "report.md").write_text("보고 내용 XYZ")
        (wt / ".task" / "rerun.sh").write_text("#!/bin/bash\n")
        (wt / "a.txt").write_text("one\nX\nthree\n")
        (wt / "brand-new.txt").write_text("n")
        r = FakeRunner(lambda argv: live({"address": s["terminal"], "status": "idle"})
                       if argv[:2] == ["hc", "ls"] else handler_ok(argv))
        self.out.truncate(0), self.out.seek(0)
        self.assertEqual(self.task.main(["review", s["id"]], r), 0)
        out = self.out.getvalue()
        for needle in ("보고 내용 XYZ", "a.txt", "brand-new.txt", "rerun.sh", "main이 앞선 커밋"):
            self.assertIn(needle, out)

    def test_resume_relaunches_continue(self):
        tdir = self.tmp / "tpl"
        tdir.mkdir()
        (tdir / "task-fix.md").write_text(
            "---\nname: task-fix\ndescription: d\ncommand: claude --model claude-sonnet-5-5 --effort high\n---\n본문\n")
        os.environ["TASK_TEMPLATE_DIR"] = str(tdir)
        try:
            s = self.create()

            def h(argv):
                if argv[:2] == ["hc", "get"]:
                    return fail("not found", 3)
                if argv[:2] == ["hc", "run"]:
                    return ok(json.dumps({"address": "t-new"}))
                return handler_ok(argv)
            r = FakeRunner(h)
            self.assertEqual(self.task.main(["resume", s["id"]], r), 0)
            run = [c for c in r.calls if c[:2] == ["hc", "run"]][0]
            self.assertEqual(run[-1], "--continue")
            i = run.index("--")
            self.assertEqual(run[i + 1:], ["claude", "--model", "claude-sonnet-5-5", "--effort", "high", "--continue"])
            pairs = list(zip(run, run[1:]))
            self.assertIn(("--cwd", s["worktree"]), pairs)
            self.assertIn("--outlive-parent", run)
            self.assertEqual(self.task.load(s["id"])["terminal"], "t-new")
        finally:
            os.environ.pop("TASK_TEMPLATE_DIR", None)

    def test_resume_refuses_live_terminal(self):
        s = self.create()
        r = FakeRunner(lambda argv: ok(json.dumps({"state": "live", "status": "idle"}))
                       if argv[:2] == ["hc", "get"] else handler_ok(argv))
        self.assertNotEqual(self.task.main(["resume", s["id"]], r), 0)
        self.assertFalse([c for c in r.calls if c[:2] == ["hc", "run"]])


if __name__ == "__main__":
    unittest.main()
