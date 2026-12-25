#!/usr/bin/env python3
"""Installs a source distribution and tests it as cibuildwheel tests a wheel.

    sdist.py SDIST PACKAGE [KEY=VALUE...]

PACKAGE is the folder of pyproject.toml, and its table [tool.cibuildwheel] says which extras and
packages a test needs and what to run. The commands run in an empty folder with a copy of what
`test-sources` lists. {project} is the working directory. Each KEY=VALUE is a config setting of
the build.
"""

import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import tomllib
import venv
from pathlib import Path


def words(value):
    return shlex.split(value) if isinstance(value, str) else value


def main(sdist, folder, *settings):
    package = Path(folder).resolve()
    with open(package / "pyproject.toml", "rb") as file:
        table = tomllib.load(file).get("tool", {}).get("cibuildwheel", {})
    table |= table.get("linux", {})
    if not table.get("test-command"):
        sys.exit(f"::error::[tool.cibuildwheel] in {folder}/pyproject.toml has no test-command.")

    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        venv.create(root / "venv", with_pip=True)
        python = root / "venv" / "bin" / "python"
        work = root / "work"
        work.mkdir()
        environment = os.environ | {
            "PATH": f"{python.parent}{os.pathsep}{os.environ['PATH']}",
            "VIRTUAL_ENV": str(root / "venv"),
            **{key: str(value) for key, value in table.get("test-environment", {}).items()},
        }

        def run(option):
            command = table[option]
            command = command if isinstance(command, str) else " && ".join(command)
            for name, path in {"project": Path.cwd(), "package": package}.items():
                command = command.replace(f"{{{name}}}", str(path))
            print(f"{option}: {command}", flush=True)
            subprocess.run(command, shell=True, check=True, cwd=work, env=environment)

        extras = ",".join(words(table.get("test-extras", [])))
        target = f"{Path(sdist).resolve()}[{extras}]" if extras else str(Path(sdist).resolve())
        install = [python, "-m", "pip", "install", "--disable-pip-version-check", "--no-cache-dir"]
        options = [f"--config-settings={setting}" for setting in settings]
        subprocess.run([*install, *options, target], check=True)
        if requires := words(table.get("test-requires", [])):
            subprocess.run([*install, *requires], check=True)
        for source in map(Path, words(table.get("test-sources", []))):
            (work / source).parent.mkdir(parents=True, exist_ok=True)
            copy = shutil.copytree if source.is_dir() else shutil.copy2
            copy(source, work / source)
        if table.get("before-test"):
            run("before-test")
        run("test-command")


if __name__ == "__main__":
    try:
        main(*sys.argv[1:])
    except subprocess.CalledProcessError as error:
        sys.exit(f"::error::The source distribution failed: {error}")
