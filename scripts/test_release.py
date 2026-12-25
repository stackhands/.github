#!/usr/bin/env python3
"""A sound release passes with its files and notes, and a fault in another is named."""

import os
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1] / "tools" / "release"
CHECK = TOOLS / "check.py"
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

    def gather(self, **parts):
        for name, text in parts.items():
            (self.root / "parts" / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / "parts" / name).write_text(text, encoding="utf-8")
        done = subprocess.run(
            ["bash", str(TOOLS / "gather.sh"), "v1.10.0", "parts", "files"],
            cwd=self.root,
            env={**os.environ, "GITHUB_REPOSITORY": "example/demo"},
            capture_output=True,
            text=True,
            check=False,
        )
        return done.returncode, done.stdout + done.stderr

    def packed(self, name):
        with tarfile.open(self.root / "files" / name) as archive:
            return sorted(member.name for member in archive if member.isfile())

    def test_the_files_of_all_artifacts_come_together(self):
        parts = {
            "bin-arm/demo-arm": "arm",
            "bin-arm/share/man/demo.1": "manual",
            "bin-x86/demo-x86": "x86",
            "bin-x86/share/man/demo.1": "manual",
        }
        code, output = self.gather(**parts)
        self.assertEqual(code, 0, output)
        names = sorted(path.name for path in (self.root / "files").iterdir())
        self.assertEqual(names, ["demo-1.10.0-share.tar.gz", "demo-arm", "demo-x86"])
        self.assertEqual(self.packed("demo-1.10.0-share.tar.gz"), ["share/man/demo.1"])

    def test_artifacts_that_disagree_are_refused(self):
        code, output = self.gather(**{"bin-arm/demo.1": "one", "bin-x86/demo.1": "two"})
        self.assertEqual(code, 1)
        self.assertIn("Two artifacts have different files with the name demo.1.", output)

    def test_a_release_without_files_has_the_sources(self):
        self.check("v1.10.0")
        code, output = self.gather()
        self.assertEqual(code, 0, output)
        self.assertIn("demo-1.10.0/Cargo.toml", self.packed("demo-1.10.0.tar.gz"))

    def test_another_name_is_no_version(self):
        self.assertEqual(self.check("nightly"), (1, "::error::The tag nightly is no version.\n"))


if __name__ == "__main__":
    unittest.main()
