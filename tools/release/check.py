#!/usr/bin/env python3
"""Check a tag before its release, and take the notes of the release from CHANGELOG.md.

    check.py v1.2.3 [NOTES]

The tag is a version, the main branch has it, each manifest at the root states the same
version, and CHANGELOG.md has a section for it. That section goes to the file NOTES.
"""

import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

TABLES = (
    ("Cargo.toml", ("package",)),
    ("Cargo.toml", ("workspace", "package")),
    ("pyproject.toml", ("project",)),
    ("Project.toml", ()),
    ("fpm.toml", ()),
)
LINES = (
    ("build.zig.zon", r'^\s*\.version\s*=\s*"([^"]+)"'),
    ("CITATION.cff", r"""^version:\s*["']?([^"'\s]+)"""),
    ("DESCRIPTION", r"^Version:\s*(\S+)"),
    ("meson.build", r"\bproject\s*\([^)]*?\bversion\s*:\s*'([^']+)'"),
)


def stated(root: Path):
    """The manifests at the root that state a version of their own, each with that version."""
    for name, version in version_fields(root):
        if isinstance(version, str) and version[:1].isdigit():
            yield name, version


def version_fields(root: Path):
    """What each manifest at the root has in the place of its version."""
    for name, keys in TABLES:
        if (root / name).is_file():
            table = tomllib.loads((root / name).read_text(encoding="utf-8"))
            for key in keys:
                table = table.get(key, {})
            yield name, table.get("version")
    if (root / "package.json").is_file():
        package = json.loads((root / "package.json").read_text(encoding="utf-8"))
        yield "package.json", package.get("version")
    for name, pattern in LINES:
        if (root / name).is_file():
            found = re.search(pattern, (root / name).read_text(encoding="utf-8"), re.MULTILINE)
            yield name, found and found[1]


def notes(changelog: str, version: str) -> str:
    """The section of a version, without its heading."""
    heading = rf"^(#{{1,3}}) (?:.*[^\w.])?v?{re.escape(version)}(?![\w.]*\w).*$"
    start = re.search(heading, changelog, re.MULTILINE)
    if start is None:
        return ""
    rest = changelog[start.end() :]
    end = re.search(rf"^(?:#{{1,{len(start[1])}}} |- - -\s*$)", rest, re.MULTILINE)
    return rest[: end.start() if end else None].strip()


def main() -> int:
    tag = sys.argv[1]
    version = tag.removeprefix("v")
    if not re.fullmatch(r"\d+\.\d+\.\d+(?:[-+.]?[0-9A-Za-z][0-9A-Za-z.+-]*)?", version):
        print(f"::error::The tag {tag} is no version.")
        return 1
    wrong = [
        f"{name} states the version {other}, and the tag is {tag}."
        for name, other in stated(Path())
        if other != version
    ]
    branches = ["git", "branch", "--remotes", "--contains", tag, "--list"]
    branches += ["origin/main", "origin/master"]
    if not subprocess.run(branches, check=True, capture_output=True, text=True).stdout.strip():
        wrong.append(f"The main branch does not have the commit of {tag}.")
    changelog = Path("CHANGELOG.md")
    text = notes(changelog.read_text(encoding="utf-8"), version) if changelog.is_file() else ""
    if not text:
        wrong.append(f"CHANGELOG.md says nothing about {version}.")
    for line in wrong:
        print(f"::error::{line}")
    if len(sys.argv) > 2:
        Path(sys.argv[2]).write_text(text + "\n", encoding="utf-8")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
