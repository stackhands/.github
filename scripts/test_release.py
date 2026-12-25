#!/usr/bin/env python3
"""tools/release/check.py lets a sound release pass, and names what is wrong in another."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CHECK = Path(__file__).resolve().parents[1] / "tools" / "release" / "check.py"
CHANGELOG = """\
# Changelog

- - -
## [v1.10.0](https://example.org/compare/v1.9.0..v1.10.0) - 2026-12-24
Reads faster.

#### Features
- read faster, since 1.1.0

- - -
## [1.1.0] - 2026-01-02

First.
"""
SOUND = {
    "CHANGELOG.md": CHANGELOG,
    "Cargo.toml": '[workspace.package]\nversion = "1.10.0"\n[package]\nversion.workspace = true\n',
    "pyproject.toml": '[project]\nname = "demo"\ndynamic = ["version"]\n',
    "package.json": '{"version": "1.10.0"}\n',
    "CITATION.cff": 'cff-version: 1.2.0\nversion: "1.10.0"\n',
    "meson.build": "project('demo', 'c',\n  version : '1.10.0')\n",
}
CANDIDATE = {name: text.replace("1.10.0", "1.10.0-rc.1") for name, text in SOUND.items()}


class Release(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.git("init", "-q", "-b", "main")
        self.git("commit", "-q", "--allow-empty", "-m", "feat: begin")

    def git(self, *args):
        name = ("-c", "user.name=T", "-c", "user.email=t@example.org")
        name += ("-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false")
        subprocess.run(["git", *name, *args], cwd=self.root, check=True, capture_output=True)

    def check(self, tag, main="HEAD", **files):
        for name, text in {**SOUND, **files}.items():
            (self.root / name).write_text(text, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "feat: demo")
        self.git("tag", tag)
        self.git("update-ref", "refs/remotes/origin/main", main)
        done = subprocess.run(
            [sys.executable, str(CHECK), tag, "notes"],
            cwd=self.root,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(done.stderr, "")
        return done.returncode, done.stdout

    def test_a_sound_release_gets_its_notes(self):
        self.assertEqual(self.check("v1.10.0"), (0, ""))
        notes = (self.root / "notes").read_text(encoding="utf-8")
        self.assertEqual(notes, "Reads faster.\n\n#### Features\n- read faster, since 1.1.0\n")

    def test_each_fault_is_named(self):
        package = {"package.json": '{"version": "1.1.1"}\n'}
        code, output = self.check("v1.1.1", main="HEAD~1", **package)
        self.assertEqual(code, 1)
        self.assertEqual(
            output.replace("::error::", "").splitlines(),
            [
                "Cargo.toml states the version 1.10.0, and the tag is v1.1.1.",
                "CITATION.cff states the version 1.10.0, and the tag is v1.1.1.",
                "meson.build states the version 1.10.0, and the tag is v1.1.1.",
                "The main branch does not have the commit of v1.1.1.",
                "CHANGELOG.md says nothing about 1.1.1.",
            ],
        )

    def test_a_prerelease_is_not_the_release(self):
        cmake = {"CMakeLists.txt": "project(demo VERSION 1.10.0)\n"}
        self.assertEqual(self.check("v1.10.0-rc.1", **CANDIDATE, **cmake), (0, ""))
        notes = {"CHANGELOG.md": CANDIDATE["CHANGELOG.md"]}
        fault = "::error::CHANGELOG.md says nothing about 1.10.0.\n"
        self.assertEqual(self.check("v1.10.0", **SOUND | notes), (1, fault))

    def test_another_name_is_no_version(self):
        self.assertEqual(self.check("nightly"), (1, "::error::The tag nightly is no version.\n"))


if __name__ == "__main__":
    unittest.main()
