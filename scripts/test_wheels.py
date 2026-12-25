#!/usr/bin/env python3
"""The scripts of tools/wheels accept a sound package and refuse a faulty one.

They install packages from PyPI, compile with cc and read with nm.
"""

import io
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "tools" / "wheels"
PYPROJECT = """\
[build-system]
requires = ["flit_core==4.2.0"]
build-backend = "flit_core.buildapi"
[project]
name = "demo"
version = "1.0.0"
description = "demo"
[project.optional-dependencies]
test = ["iniconfig==2.3.0"]
[tool.cibuildwheel]
{table}
"""
TABLE = """\
test-extras = ["test"]
test-sources = ["tests"]
before-test = "touch {package}/before"
test-command = ["ls {project}/before", "python tests/check.py"]
"""
CHECK = """\
import os
import demo, iniconfig
assert demo.__file__.startswith(os.environ["VIRTUAL_ENV"]), demo.__file__
assert os.listdir() == ["tests"], os.listdir()
"""


class Folder(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def run_script(self, name, *arguments):
        done = subprocess.run(
            [sys.executable, SCRIPTS / name, *arguments],
            cwd=self.root,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        return done.returncode, done.stdout


class SourceDistribution(Folder):
    def install(self, table=TABLE, module="demo.py"):
        pyproject = PYPROJECT.format(table=table)
        (self.root / "tests").mkdir()
        (self.root / "tests" / "check.py").write_text(CHECK, encoding="utf-8")
        (self.root / "pyproject.toml").write_text(pyproject, encoding="utf-8")
        with tarfile.open(self.root / "demo.tar.gz", "w:gz") as archive:
            for name, text in {"pyproject.toml": pyproject, module: "", "PKG-INFO": ""}.items():
                member = tarfile.TarInfo(f"demo-1.0.0/{name}")
                member.size, member.mtime = len(text), 1_000_000_000
                archive.addfile(member, io.BytesIO(text.encode()))
        return self.run_script("sdist.py", "demo.tar.gz", ".")

    def test_a_complete_one_passes_its_tests(self):
        code, output = self.install()
        self.assertEqual(code, 0, output)

    def test_a_missing_file_is_found(self):
        code, output = self.install(module="other.py")
        self.assertEqual(code, 1, output)
        self.assertIn("::error::The source distribution failed", output)

    def test_a_package_without_a_test_is_refused(self):
        code, output = self.install(table="")
        self.assertEqual(code, 1, output)
        self.assertIn("has no test-command", output)


class Exports(Folder):
    def wheel(self, source, name="demo.cpython-314-x86_64-linux-gnu.so"):
        (self.root / "demo.c").write_text(source, encoding="utf-8")
        built = self.root / "demo.so"
        subprocess.run(["cc", "-shared", "-fPIC", "-o", built, "demo.c"], cwd=self.root, check=True)
        with zipfile.ZipFile(self.root / "demo.whl", "w") as archive:
            archive.write(built, f"demo/{name}")
            archive.write(built, "demo/lib/libother.so")
        return self.run_script("exports.py", "demo.whl")

    def test_the_init_function_alone_passes(self):
        code, output = self.wheel(
            "static int help(void) { return 1; } int PyInit_demo(void) { return help(); }"
        )
        self.assertEqual(code, 0, output)
        code, output = self.wheel("int PyModExport_demo(void) { return 1; }", "demo.abi3t.so")
        self.assertEqual(code, 0, output)

    def test_another_function_is_named(self):
        code, output = self.wheel(
            "int help(void) { return 1; } int PyInit_demo(void) { return help(); }"
        )
        self.assertEqual(code, 1, output)
        self.assertIn("exports PyInit_demo help", output)

    def test_a_wheel_without_an_extension_module_is_refused(self):
        code, output = self.wheel("int help(void) { return 1; }", "libdemo.so")
        self.assertEqual(code, 1, output)
        self.assertIn("demo.whl has no extension module", output)


if __name__ == "__main__":
    unittest.main()
