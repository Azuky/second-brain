"""Tests for lib/second_brain/common.py and the lib/sb.py dispatcher."""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from second_brain import common
from tests.py.helpers import to_msys

LIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "lib")


def read_input(raw: bytes) -> dict:
    fake = mock.Mock(buffer=io.BytesIO(raw))
    with mock.patch("sys.stdin", fake):
        return common.read_hook_input()


class ReadHookInput(unittest.TestCase):
    def test_object(self):
        self.assertEqual(read_input(b'{"cwd":"/a b/c","x":1}'), {"cwd": "/a b/c", "x": 1})

    def test_whitespace_around_colon(self):
        self.assertEqual(read_input(b'{"k" : "v"}'), {"k": "v"})

    def test_escapes(self):
        self.assertEqual(read_input(b'{"k":"a\\"b\\\\c\\/d\\nx\\ty"}')["k"], 'a"b\\c/d\nx\ty')

    def test_windows_path(self):
        self.assertEqual(read_input(b'{"cwd":"C:\\\\Users\\\\Ana"}')["cwd"], "C:\\Users\\Ana")

    def test_bad_input_is_empty(self):
        for raw in (b"", b"not json {{{", b"\xff\xfe", b"[1,2]", b'"s"', b"null"):
            self.assertEqual(read_input(raw), {}, raw)

    def test_bool(self):
        self.assertIs(read_input(b'{"stop_hook_active": true}')["stop_hook_active"], True)


class Emit(unittest.TestCase):
    def test_compact_utf8_round_trip(self):
        obj = {"a": 'q" b\\ n\nt\tr\r\x01é', "b": "%s"}
        out = io.StringIO()
        with mock.patch("sys.stdout", out):
            common.emit(obj)
        text = out.getvalue()
        self.assertTrue(text.endswith("\n"))
        self.assertEqual(text, '{"a":"q\\" b\\\\ n\\nt\\tr\\r\\u0001é","b":"%s"}\n')
        self.assertIn("é", text)
        self.assertEqual(json.loads(text), obj)


class NormalizePath(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        p = mock.patch.dict(os.environ, {"HOME": self.home})
        p.start()
        self.addCleanup(p.stop)

    def test_tilde(self):
        self.assertEqual(common.normalize_path("~/x", False), self.home + "/x")
        self.assertEqual(common.normalize_path("~", False), self.home)

    def test_trailing_slash(self):
        self.assertEqual(common.normalize_path("/a/b/", False), "/a/b")
        self.assertEqual(common.normalize_path("/", False), "/")
        self.assertEqual(common.normalize_path("a\\", False), "a")

    def test_spaces(self):
        self.assertEqual(common.normalize_path("/a b/c d", False), "/a b/c d")

    def test_msys_to_windows(self):
        self.assertEqual(common.normalize_path("/c/Users/Ana/My Brain/", True), "C:\\Users\\Ana\\My Brain")
        self.assertEqual(common.normalize_path("/d/x", True), "D:\\x")
        self.assertEqual(common.normalize_path("/c", True), "C:\\")

    def test_msys_untouched_off_windows(self):
        self.assertEqual(common.normalize_path("/c/Users/Ana/", False), "/c/Users/Ana")

    def test_native_windows_unchanged(self):
        self.assertEqual(common.normalize_path("C:\\x", True), "C:\\x")


class AbsolutePath(unittest.TestCase):
    @unittest.skipIf(os.name == "nt", "MSYS /a/... is a drive path on Windows")
    def test_lexical(self):
        self.assertEqual(common.absolute_path("/a/b/../c/./d/"), "/a/c/d")
        self.assertEqual(common.absolute_path("/../.."), "/")
        self.assertEqual(common.absolute_path("//a"), "/a")

    def test_lexical_cwd(self):
        self.assertEqual(common.absolute_path("x/../y/./z/"), os.path.join(os.getcwd(), "y", "z"))
        self.assertEqual(common.absolute_path("x/y"), os.path.join(os.getcwd(), "x", "y"))


class HookCwd(unittest.TestCase):
    def test_from_data(self):
        self.assertEqual(common.hook_cwd({"cwd": "/some/dir"}), "/some/dir")

    def test_fallback(self):
        self.assertEqual(common.hook_cwd({}), os.getcwd())
        self.assertEqual(common.hook_cwd({"cwd": ""}), os.getcwd())
        self.assertEqual(common.hook_cwd({"cwd": 3}), os.getcwd())


class ProjectContextPath(unittest.TestCase):
    def assertSamePath(self, got, want):
        self.assertIsNotNone(got)
        self.assertEqual(os.path.normcase(os.path.normpath(got)), os.path.normcase(os.path.normpath(want)))

    def setUp(self):
        self.box = tempfile.mkdtemp()
        self.home = os.path.join(self.box, "home")
        self.repo = os.path.join(self.box, "repo")
        os.makedirs(self.home)
        os.makedirs(self.repo)
        p = mock.patch.dict(os.environ, {"HOME": self.home})
        p.start()
        self.addCleanup(p.stop)

    def ctx(self, vault):
        d = os.path.join(self.home, vault, "projects", "p")
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, "CONTEXT.md")
        open(path, "w").close()
        return path

    def local(self, text, newline="\n"):
        with open(os.path.join(self.repo, "CLAUDE.local.md"), "w", newline=newline) as f:
            f.write(text)

    def test_found_and_missing(self):
        path = self.ctx("v")
        self.local("Live state: `~/v/projects/p/CONTEXT.md`\n")
        self.assertSamePath(common.project_context_path(self.repo), path)
        os.remove(path)
        self.assertIsNone(common.project_context_path(self.repo))

    def test_no_claude_local(self):
        self.assertIsNone(common.project_context_path(os.path.join(self.box, "none")))

    def test_backticked_spaced(self):
        path = self.ctx("my vault")
        self.local("Live state: `%s/my vault/projects/p/CONTEXT.md`\n" % to_msys(self.home))
        self.assertSamePath(common.project_context_path(self.repo), path)
        self.local("Live state: `~/my vault/projects/p/CONTEXT.md`\n")
        self.assertSamePath(common.project_context_path(self.repo), path)

    def test_unquoted_plain(self):
        path = self.ctx("v")
        self.local("Live state: see ~/v/projects/p/CONTEXT.md (x)\n")
        self.assertSamePath(common.project_context_path(self.repo), path)

    def test_falls_back_past_missing_quoted(self):
        path = self.ctx("v")
        self.local("Old: `~/gone dir/projects/p/CONTEXT.md` and ~/v/projects/p/CONTEXT.md\n")
        self.assertSamePath(common.project_context_path(self.repo), path)

    def test_crlf(self):
        path = self.ctx("v")
        self.local("a\r\nLive state: `~/v/projects/p/CONTEXT.md`\r\nb\r\n", newline="")
        self.assertSamePath(common.project_context_path(self.repo), path)
        self.local("Live state: ~/v/projects/p/CONTEXT.md\r\n", newline="")
        self.assertSamePath(common.project_context_path(self.repo), path)


class SessionId(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(common.session_id({"session_id": "abc-123"}), "abc-123")

    def test_rejected(self):
        for bad in ("", "a/b", "a\\b", "..x", "a:b", None, 5):
            self.assertIsNone(common.session_id({"session_id": bad}), bad)
        self.assertIsNone(common.session_id({}))


class ModifiedWithinMin(unittest.TestCase):
    def test_window(self):
        d = tempfile.mkdtemp()
        new, old = os.path.join(d, "new"), os.path.join(d, "old")
        open(new, "w").close()
        open(old, "w").close()
        os.utime(old, (1577836800, 1577836800))
        self.assertTrue(common.modified_within_min(new, 5))
        self.assertFalse(common.modified_within_min(old, 5))
        self.assertFalse(common.modified_within_min(os.path.join(d, "missing"), 5))


class Dispatcher(unittest.TestCase):
    def run_sb(self, *args):
        return subprocess.run([sys.executable, "-I", os.path.join(LIB, "sb.py")] + list(args),
                              capture_output=True, text=True)

    def test_unknown_command(self):
        for args in ([], ["nope"]):
            r = self.run_sb(*args)
            self.assertEqual(r.returncode, 2)
            self.assertIn("usage: sb.py", r.stderr)

    def test_broken_module_is_not_usage(self):
        # A module that fails to import must surface its error, not exit 2 (a Stop hook exit 2 blocks).
        with tempfile.TemporaryDirectory() as d:
            lib = os.path.join(d, "lib")
            shutil.copytree(LIB, lib)
            with open(os.path.join(lib, "second_brain", "migrate_sbm.py"), "w") as f:
                f.write("import nosuchmodule\n")
            r = subprocess.run([sys.executable, "-I", os.path.join(lib, "sb.py"), "migrate-sbm", "--plan"],
                               capture_output=True, text=True, stdin=subprocess.DEVNULL)
        # 7 = "could not complete": never 2 (blocks a Stop hook) nor 1 (migrate-sbm "nothing to migrate")
        self.assertEqual(r.returncode, 7, r.stderr)
        self.assertIn("nosuchmodule", r.stderr)
        self.assertNotIn("usage:", r.stderr)


if __name__ == "__main__":
    unittest.main()
