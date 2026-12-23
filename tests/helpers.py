"""시험 도우미: bin/task 불러오기, 임시 git 저장소, 가짜 Runner."""
import contextlib
import importlib.machinery
import io
import importlib.util
import json
import os
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_task():
    path = str(ROOT / "bin" / "task")
    loader = importlib.machinery.SourceFileLoader("task", path)
    spec = importlib.util.spec_from_loader("task", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def git(cwd, *args, check=True):
    return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True,
                          text=True, check=check)


def make_repo(tmp: Path, name: str = "repo") -> Path:
    """main 브랜치와 첫 커밋이 있는 임시 저장소."""
    repo = Path(tmp) / name
    repo.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
    git(repo, "config", "user.name", "t")
    git(repo, "config", "user.email", "t@example.com")
    (repo / "a.txt").write_text("one\ntwo\nthree\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "init")
    return repo


def ok(stdout: str = "") -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess([], 0, stdout=stdout, stderr="")


def fail(stderr: str = "boom", code: int = 1) -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess([], code, stdout="", stderr=stderr)


class FakeRunner:
    """handler(argv) -> CompletedProcess | None. None이면 진짜로 실행(git 등)."""

    def __init__(self, handler=None):
        self.handler = handler or (lambda argv: None)
        self.calls = []

    def run(self, argv, cwd=None, input=None):
        argv = [str(a) for a in argv]
        self.calls.append(argv)
        res = self.handler(argv)
        if res is not None:
            return res
        if argv[0] in ("hc", "herdr-app"):  # 시험은 진짜 hc·herdr-app을 절대 부르지 않는다
            raise AssertionError(f"처리기가 없는 hc/herdr-app 호출: {argv}")
        return subprocess.run(argv, cwd=cwd, capture_output=True, text=True, input=input)


class StateDirMixin:
    """TASK_STATE_DIR을 임시 폴더로 돌린다."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()  # macOS: /var -> /private/var
        self._old = os.environ.get("TASK_STATE_DIR")
        os.environ["TASK_STATE_DIR"] = str(self.tmp / "state")
        self.task = load_task()
        self._out = contextlib.redirect_stdout(io.StringIO())
        self.out = self._out.__enter__()

    def tearDown(self):
        self._out.__exit__(None, None, None)
        if self._old is None:
            os.environ.pop("TASK_STATE_DIR", None)
        else:
            os.environ["TASK_STATE_DIR"] = self._old
        self._tmp.cleanup()


def handler_ok(argv, counter=[0]):
    """space.new / hc run / 나머지 hc·herdr-app은 성공으로 흉내."""
    if argv[:3] == ["herdr-app", "do", "space.new"]:
        return ok(json.dumps({"space": "sp" + next_id(counter)}))
    if argv[:2] == ["herdr-app", "do"]:
        return ok("{}")
    if argv[:2] == ["hc", "run"]:
        return ok(json.dumps({"address": "t-fake" + next_id(counter), "first_message": {"sent": True}}))
    if argv[:1] == ["hc"]:  # 진짜 hc가 시험 중에 실행되면 안 된다
        return ok("{}")
    return None


def next_id(counter, start=0):
    counter[0] += 1
    return str(start + counter[0])


class TaskEnvMixin(StateDirMixin):
    """임시 저장소 + HC_TERMINAL_ID=t-test + 작업을 만드는 도우미."""

    def setUp(self):
        super().setUp()
        self._old_hc = os.environ.get("HC_TERMINAL_ID")
        self._old_poll = os.environ.get("TASK_POLL_SECONDS")
        os.environ["HC_TERMINAL_ID"] = "t-test"
        os.environ["TASK_POLL_SECONDS"] = "0"
        self.repo = make_repo(self.tmp, "repo-x")
        self.job = self.tmp / "job.md"
        self.job.write_text("작업 글")

    def tearDown(self):
        for k, v in (("HC_TERMINAL_ID", self._old_hc), ("TASK_POLL_SECONDS", self._old_poll)):
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        super().tearDown()

    def create(self, slug="job-a", kind="fix", handler=None):
        n = len(self.task.list_states())
        r = FakeRunner(handler or handler_ok)
        rc = self.task.main(["new", kind, slug, "--title", f"제목 {slug}", "--file", str(self.job),
                             "--repo", str(self.repo)], r)
        assert rc == 0, rc
        return [s for s in self.task.list_states()][n]
