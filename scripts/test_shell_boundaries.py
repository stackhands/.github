#!/usr/bin/env python3
"""Shell-boundary audit fails closed on missing trees and comment-only matches."""
import importlib.util
import tempfile
import unittest
from pathlib import Path

AUDIT = Path(__file__).resolve().parent.parent.parent / "audit-shell-boundaries.py"


def load():
    spec = importlib.util.spec_from_file_location("audit_shell_boundaries", AUDIT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@unittest.skipUnless(AUDIT.is_file(), "requires parent stackhands workspace")
class ShellBoundaries(unittest.TestCase):
    def test_live_workspace_is_clean(self):
        audit = load()
        failures, scanned = audit.check()
        self.assertEqual(failures, [], "\n".join(failures))
        self.assertGreaterEqual(scanned, 7)

    def test_missing_trees_fail(self):
        audit = load()
        with tempfile.TemporaryDirectory() as tmp:
            failures, scanned = audit.check(Path(tmp), Path(tmp) / "missing-eb-stack")
        self.assertGreater(len(failures), 0)
        self.assertEqual(scanned, 0)
        self.assertTrue(any("missing" in item for item in failures))

    def test_comment_does_not_satisfy_a_required_function(self):
        audit = load()
        text = "// fn extract_tar_safe\nfn extract_real() {}\n"
        cleaned = audit.strip_rust_comments(text)
        self.assertIsNone(__import__("re").search(r"\bfn extract_tar_safe\b", cleaned))

    def test_path_segment_and_shell_patterns(self):
        audit = load()
        self.assertTrue(audit.zon_path_escapes('.{\n    .path = "vendor/../../outside",\n}\n'))
        self.assertFalse(audit.zon_path_escapes('// .path = "vendor/../../outside"\n.{\n}\n'))
        self.assertIsNotNone(audit.SNAKE_SHELL_RE.search("subprocess.run(cmd, shell=True)\n"))
        self.assertIsNotNone(audit.SNAKE_SHELL_RE.search('os.system("id")\n'))
        self.assertIsNotNone(audit.SHELL_WRAPPER_RE.search('"/usr/bin/sh"'))
        self.assertIsNotNone(audit.SHELL_WRAPPER_RE.search('"sh",  "-c"'))


if __name__ == "__main__":
    unittest.main()
