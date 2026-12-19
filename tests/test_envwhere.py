import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

from envwhere.cli import main
from envwhere.scan import Source, scan_file
from envwhere.trace import trace


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path


class TraceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = os.path.join(self.tmp.name, "home")
        os.makedirs(self.home)
        self.bashrc = os.path.join(self.home, ".bashrc")

    def tearDown(self):
        self.tmp.cleanup()

    def run_trace(self, name, env=None, extra_files=()):
        sources = [Source(self.bashrc, "user", os.path.isfile(self.bashrc))]
        for path in extra_files:
            sources.insert(0, Source(path, "system", os.path.isfile(path)))
        return trace(name, env=env or {}, sources=sources, shell="bash", check_systemd=False)

    def test_value_matching_the_file(self):
        write(self.bashrc, "export FOO=bar\n")
        t = self.run_trace("FOO", {"FOO": "bar"})
        self.assertEqual(t.verdict, "matches-file")
        self.assertEqual(t.links[0].where, self.bashrc)
        self.assertEqual(t.links[0].line, 1)
        self.assertTrue(t.links[0].exported)

    def test_set_but_not_exported(self):
        write(self.bashrc, "FOO=bar\n")
        t = self.run_trace("FOO", {})
        self.assertEqual(t.verdict, "set-not-exported")
        self.assertIn("never exported", t.cause)
        self.assertTrue(any("export FOO" in step for step in t.fix))

    def test_exported_but_missing_from_this_process(self):
        write(self.bashrc, "export FOO=bar\n")
        t = self.run_trace("FOO", {})
        self.assertEqual(t.verdict, "set-but-not-loaded")

    def test_nothing_sets_it_but_the_process_has_it(self):
        t = self.run_trace("FOO", {"FOO": "bar"})
        self.assertEqual(t.verdict, "from-outside")
        self.assertIn("parent process", t.cause)

    def test_expansion_is_not_guessed(self):
        write(self.bashrc, 'export FOO="$HOME/x"\n')
        t = self.run_trace("FOO", {"FOO": "/home/a/x"})
        self.assertEqual(t.verdict, "expansion")
        self.assertIn("cannot be checked", t.cause)

    def test_value_changed_after_the_files(self):
        write(self.bashrc, "export FOO=one\n")
        t = self.run_trace("FOO", {"FOO": "two"})
        self.assertEqual(t.verdict, "changed-after")

    def test_nothing_anywhere(self):
        t = self.run_trace("FOO", {})
        self.assertEqual(t.verdict, "not-set")

    def test_chain_keeps_file_order(self):
        system = write(os.path.join(self.tmp.name, "etc", "profile"), "export FOO=first\n")
        write(self.bashrc, "export FOO=second\n")
        t = self.run_trace("FOO", {"FOO": "second"}, extra_files=[system])
        self.assertEqual([l.where for l in t.links], [system, self.bashrc])
        self.assertEqual(t.verdict, "matches-file")

    def test_container_is_named_as_unseen(self):
        with mock.patch("envwhere.trace.container_hint", return_value="inside a Docker container"):
            t = self.run_trace("FOO", {"FOO": "bar"})
        self.assertEqual(t.verdict, "from-outside")
        self.assertTrue(any(l.kind == "container" for l in t.links))
        self.assertIn("Docker", t.cause)


class ScanTests(unittest.TestCase):
    def test_comments_quotes_and_other_variables(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, ".bashrc")
            write(path, "\n".join([
                "# export FOO=commented",
                "export OTHER=1",
                "export FOO='quoted value'",
                'FOO=plain # trailing comment',
            ]) + "\n")
            found = scan_file(path, "FOO")
        self.assertEqual(len(found), 2)
        self.assertEqual(found[0].line, 3)
        self.assertEqual(found[0].literal, "quoted value")
        self.assertTrue(found[0].exported)
        self.assertEqual(found[1].literal, "plain")
        self.assertFalse(found[1].exported)

    def test_missing_file_returns_nothing(self):
        self.assertEqual(scan_file("/nonexistent/.bashrc", "FOO"), [])


class CliTests(unittest.TestCase):
    def run_cli(self, argv):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(argv)
        return code, buf.getvalue()

    def test_json_shape(self):
        code, out = self.run_cli(["PATH", "--json", "--no-systemd"])
        payload = json.loads(out)
        self.assertEqual(payload["tool"], "envwhere")
        self.assertEqual(payload["name"], "PATH")
        self.assertIn("chain", payload)
        self.assertIn("scanned", payload)
        self.assertIn(code, (0, 1))

    def test_render_lists_scanned_files(self):
        code, out = self.run_cli(["PATH", "--no-systemd"])
        self.assertIn("VERDICT", out)
        self.assertIn("FINAL VALUE", out)
        self.assertIn("SCANNED", out)
        self.assertIn("did not exist", out)

    def test_bad_name_is_usage_error(self):
        code, _ = self.run_cli(["not a name"])
        self.assertEqual(code, 3)


class ExitCodeTests(unittest.TestCase):
    def test_bad_flag_exits_three(self):
        import contextlib
        import io
        with self.assertRaises(SystemExit) as caught:
            with contextlib.redirect_stderr(io.StringIO()):
                main(["--nonsense-flag"])
        self.assertEqual(caught.exception.code, 3)


if __name__ == "__main__":
    unittest.main()
