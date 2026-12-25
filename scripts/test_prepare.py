#!/usr/bin/env python3
"""tools/release/prepare.py moves the version of a project and nothing else."""

import subprocess
import tempfile
import unittest
from pathlib import Path

PREPARE = Path(__file__).resolve().parents[1] / "tools" / "release" / "prepare.py"
CARGO = """\
[workspace]
members = [
  "crates/demo",
  "crates/tool",
]

[workspace.package]
version = "1.9.0"

[workspace.dependencies]
demo = {{ path = "crates/demo", version = "={demo}" }}
other = {{ version = "1.9.0" }}
"""
LOCK = """\
version = 4

[[package]]
name = "demo"
version = "1.9.0"
dependencies = [
 "other",
]

[[package]]
name = "other"
version = "1.9.0"
source = "registry+https://github.com/rust-lang/crates.io-index"

[[package]]
name = "tool"
version = "0.3.0"
"""
UV = """\
[[package]]
name = "demo"
version = "1.9.0"
source = { editable = "." }

[[package]]
name = "other"
version = "1.9.0"
source = { registry = "https://pypi.org/simple" }
"""
CODEMETA = """\
{
  "softwareRequirements": [{"name": "other", "version": "1.9.0"}],
  "version": "1.9.0",
  "dateCreated": "2024-01-01",
  "datePublished": "2026-01-02"
}
"""
CITATION = """\
cff-version: 1.2.0
version: "1.9.0"
date-released: "2026-01-02"
references:
  - title: other
    version: "1.9.0"
"""
HEADER = """\
#define DEMO_VERSION "1.9.0"
#define DEMO_VERSION_MAJOR 1
#define DEMO_VERSION_MINOR 9
#define DEMO_VERSION_PATCH 0
#define DEMO_ABI_MAJOR 1
"""
MEERKAT = """\
[version]
files = [
  "include/demo.h",
  "README.md",
  { path = "docs/install.md", text = "find_package(demo {minor} " },
]
"""
TOWNCRIER = """\
[tool.towncrier]
directory = "changelog.d"
filename = "CHANGELOG.md"
title_format = "## {version} ({project_date})"
ignore = []

[[tool.towncrier.type]]
directory = "feature"
name = "Features"
showcontent = true
"""
PROJECT = {
    "Cargo.toml": CARGO.format(demo="1.9.0"),
    "Cargo.lock": LOCK,
    "uv.lock": UV,
    "crates/demo/Cargo.toml": '[package]\nname = "demo"\nversion.workspace = true\n',
    "crates/tool/Cargo.toml": '[package]\nname = "tool"\nversion = "0.3.0"\n',
    "python/pyproject.toml": '[project]\nversion = "1.9.0"\n\n[tool.other]\nversion = "1.9.0"\n',
    "tests/fixtures/pyproject.toml": '[project]\nversion = "1.9.0"\n',
    "meson.build": "project('demo', 'c',\n  meson_version: '>=1.9.0',\n  version: '1.9.0')\n",
    "codemeta.json": CODEMETA,
    "CITATION.cff": CITATION,
    "include/demo.h": HEADER,
    "README.md": "`demo@v1.9.0`, not 11.9.0 or 1.9.0.1. Release 1.9.0.\n",
    "docs/install.md": "find_package(demo 1.9 REQUIRED), new in 1.9.0\n",
    "docs/news.md": "New in 1.9.0.\n",
    "meerkat.toml": MEERKAT,
    "towncrier.toml": TOWNCRIER,
    "changelog.d/+read.feature.md": "Reads faster.\n",
    "CHANGELOG.md": "",
}
RELEASED = {
    "Cargo.toml": CARGO.format(demo="1.10.0").replace('version = "1.9.0"\n\n', 'version = "1.10.0"\n\n'),
    "Cargo.lock": LOCK.replace("1.9.0", "1.10.0", 1),
    "uv.lock": UV.replace("1.9.0", "1.10.0", 1),
    "python/pyproject.toml": '[project]\nversion = "1.10.0"\n\n[tool.other]\nversion = "1.9.0"\n',
    "meson.build": "project('demo', 'c',\n  meson_version: '>=1.9.0',\n  version: '1.10.0')\n",
    "codemeta.json": CODEMETA.replace('  "version": "1.9.0"', '  "version": "1.10.0"').replace(
        "2026-01-02", "2026-12-25"
    ),
    "CITATION.cff": CITATION.replace("1.9.0", "1.10.0", 1).replace("2026-01-02", "2026-12-25"),
    "include/demo.h": HEADER.replace("1.9.0", "1.10.0").replace("MINOR 9", "MINOR 10"),
    "README.md": "`demo@v1.10.0`, not 11.9.0 or 1.9.0.1. Release 1.10.0.\n",
    "docs/install.md": "find_package(demo 1.10 REQUIRED), new in 1.9.0\n",
    "changelog.d/+read.feature.md": None,
    "CHANGELOG.md": "## 1.10.0 (2026-12-25)\n\n### Features\n\n- Reads faster.\n",
}


class Prepare(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def prepare(self, *args, **changed):
        project = {**PROJECT, **changed}
        for name, text in project.items():
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_text(text, encoding="utf-8")
        self.before = project
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        subprocess.run(["git", "add", "-A"], cwd=self.root, check=True)
        command = ["pipx", "run", str(PREPARE), *args]
        done = subprocess.run(command, cwd=self.root, capture_output=True, text=True, check=False)
        return done.returncode, done.stdout + done.stderr

    def texts(self):
        found = {}
        for name in self.before:
            path = self.root / name
            found[name] = path.read_text(encoding="utf-8") if path.exists() else None
        return found

    def test_the_version_moves_and_nothing_else(self):
        code, output = self.prepare("1.10.0", "--date", "2026-12-25")
        self.assertEqual(code, 0, output)
        texts = self.texts()
        texts["CHANGELOG.md"] = texts["CHANGELOG.md"].strip() + "\n"
        self.assertEqual(texts, {**PROJECT, **RELEASED})

    def test_cmake_and_fpm_leave_out_the_suffix(self):
        def files(version, numbers):
            return {
                "CMakeLists.txt": f"project(demo\n  VERSION {numbers} LANGUAGES C)\n",
                "fpm.toml": f'name = "demo"\nversion = "{numbers}"\n',
                "meson.build": f"project('demo', 'c', version: '{version}')\n",
            }

        rest = {"Cargo.toml": "", "meerkat.toml": "", "codemeta.json": "{}", "CITATION.cff": ""}
        for new, numbers in {"1.10.0-rc.1": "1.10.0", "1.9.0": "1.9.0"}.items():
            with self.subTest(new):
                old = files("1.9.0-rc.2", "1.9.0")
                code, output = self.prepare(new, "--date", "2026-12-25", **rest, **old)
                self.assertEqual(code, 0, output)
                texts = self.texts()
                self.assertEqual({name: texts[name] for name in old}, files(new, numbers))

    def test_a_refused_release_changes_nothing(self):
        cases = {
            "nightly is no version.": (["nightly"], {}),
            "The project states the version 1.9.0 already.": (["v1.9.0"], {}),
            "meson.build states the version 1.8.0, not 1.9.0.": (
                ["1.10.0"],
                {"meson.build": "project('demo', 'c', version: '1.8.0')\n"},
            ),
            "README.md does not name the version 1.9.0.": (["1.10.0"], {"README.md": "demo\n"}),
            "docs/install.md does not have the text 'find_package(demo 1.9 '.": (
                ["1.10.0"],
                {"docs/install.md": "find_package(demo 1.8 REQUIRED)\n"},
            ),
        }
        for fault, (args, changed) in cases.items():
            with self.subTest(fault):
                code, output = self.prepare(*args, **changed)
                self.assertEqual((code, output.splitlines()[-1:]), (1, [fault]))
                self.assertEqual(self.texts(), self.before)

    def test_a_check_names_each_fault(self):
        self.assertEqual(self.prepare("--check")[0], 0)
        header = HEADER.replace("MINOR 9", "MINOR 8")
        code, output = self.prepare(
            "--check", **{"include/demo.h": header, "codemeta.json": '{"version": "1.8.0"}\n'}
        )
        self.assertEqual(code, 1)
        self.assertIn("codemeta.json states the version 1.8.0, not 1.9.0.", output)
        self.assertIn("include/demo.h has a macro with another version than 1.9.0.", output)
        self.assertEqual(self.texts(), self.before)

    def test_a_fragment_without_a_known_type_fails(self):
        code, output = self.prepare("--check", **{"changelog.d/+read.speed.md": "Reads faster.\n"})
        self.assertEqual(code, 1)
        self.assertIn("+read.speed.md", output)


if __name__ == "__main__":
    unittest.main()
