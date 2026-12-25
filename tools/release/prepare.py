#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["towncrier==26.9.0"]
# ///
"""Give every file of a project the version of its next release, and write its changelog.

    prepare.py 1.2.3 [--date 2026-12-25]
    prepare.py --check

The version of a project is the one that its first manifest at the root states, or the last
tag if none does. Every manifest at the root states that version. A manifest in a folder
belongs to the project if it states the same version, and has a version of its own otherwise.
The entries of the project in Cargo.lock and uv.lock move along, and so do the dates in
CITATION.cff, codemeta.json, .zenodo.json and DESCRIPTION. No dependency moves.
CMakeLists.txt and fpm.toml state 1.2.3 for the prerelease 1.2.3-rc.1.

Every other file that names the version is listed in meerkat.toml:

    [version]
    files = [
      "README.md",
      { path = "docs/install.md", text = "find_package(demo {minor} " },
    ]

In a listed file each mention of the version changes, and so do the macros that end in
VERSION_MAJOR, VERSION_MINOR and VERSION_PATCH. With `text` only that text changes, in which
{version} is 1.2.3, {minor} is 1.2 and {major} is 1.

With a towncrier configuration the fragments become a section of the changelog. `--check`
changes nothing. It fails if a file disagrees or a fragment has no known type.
"""

import argparse
import datetime
import os
import re
import subprocess
import sys
import tomllib
from collections.abc import Iterator
from pathlib import Path

VERSION = r"\d+\.\d+\.\d+(?:[-+.]?[0-9A-Za-z][0-9A-Za-z.+-]*)?"
FOREIGN = {"fixtures", "node_modules", "subprojects", "subrepos", "testdata", "third_party", "vendor"}

TABLES = {
    "Cargo.toml": ("package", "workspace.package"),
    "pyproject.toml": ("project", "tool.towncrier"),
    "fpm.toml": ("",),
    "Project.toml": ("",),
    "pixi.toml": ("workspace", "project", "package"),
    "towncrier.toml": ("tool.towncrier",),
}
LINES = {
    "build.zig.zon": r'^\s*\.version\s*=\s*"([^"]+)"',
    "CITATION.cff": r"""^version:\s*["']?([^"'\s]+)""",
    "DESCRIPTION": r"^Version:\s*(\S+)",
    "meson.build": r"\bproject\s*\((?:[^()]|\([^()]*\))*?\bversion\s*:\s*'([^']+)'",
    "CMakeLists.txt": r"(?i:^\s*project)\s*\([^)]*?\bVERSION\s+(\d[\w.+-]*)",
    "VERSION": r"\A(\S+)\s*\Z",
    "VERSION.txt": r"\A(\S+)\s*\Z",
    "version.txt": r"\A(\S+)\s*\Z",
    "recipe.yaml": r"""^\s+version:\s*["']?(\d[^"'\s]*)""",
    "package.nix": r'^\s*version\s*=\s*"([^"]+)"',
    "flake.nix": r'^\s*version\s*=\s*"([^"]+)"',
    "version.rb": r"""^\s*VERSION\s*=\s*["']([^"']+)""",
    "__init__.py": r"""^__version__\s*=\s*["']([^"']+)""",
    "_version.py": r"""^__version__\s*=\s*["']([^"']+)""",
    "conf.py": r"""^(?:release|version)\s*=\s*["'](\d[^"']*)""",
}
OBJECTS = {"package.json", "codemeta.json", ".zenodo.json", "plugin.json", "server.json"}
KNOWN = [*TABLES, "package.json", *LINES, "codemeta.json", ".zenodo.json", "plugin.json", "server.json"]
# CMake and fpm refuse a version with a suffix.
NUMBERS_ONLY = {"CMakeLists.txt", "fpm.toml"}
DATES = {
    "CITATION.cff": r"""^date-released:\s*["']?(\d{4}-\d\d-\d\d)""",
    "DESCRIPTION": r"^Date:\s*(\d{4}-\d\d-\d\d)",
    "codemeta.json": r'^\s*"(?:datePublished|dateModified)"\s*:\s*"(\d{4}-\d\d-\d\d)',
    ".zenodo.json": r'^\s*"publication_date"\s*:\s*"(\d{4}-\d\d-\d\d)',
}
LOCKED = {
    "Cargo.lock": r'^name = "([^"]+)"\nversion = "({old})"\n(?!source = )',
    "uv.lock": r'^version = "({old})"\nsource = \{{ (?:editable|virtual|directory) = ',
}
MACRO = r"(?m)^(\s*#\s*define\s+\w*VERSION_(MAJOR|MINOR|PATCH)\s+)\d+"

Span = tuple[int, int]


class Refused(Exception):
    """The release cannot be prepared, and the message says why."""


def groups(pattern: str, text: str) -> Iterator[Span]:
    """Where the last group of a pattern stands in a text."""
    for found in re.finditer(pattern, text, re.MULTILINE):
        yield found.span(found.re.groups)


def in_tables(text: str, tables: tuple[str, ...]) -> Iterator[Span]:
    """Where the named tables of a TOML text state their version."""
    table = ""
    for line in re.finditer(r"^.*$", text, re.MULTILINE):
        if head := re.fullmatch(r"\s*\[{1,2}\s*([\w.\"-]+)\s*\]{1,2}\s*(?:#.*)?", line[0]):
            table = head[1]
        elif table in tables and (own := re.match(r'\s*version\s*=\s*"([^"]+)"', line[0])):
            yield line.start() + own.start(1), line.start() + own.end(1)


def in_object(text: str, deep: bool) -> Iterator[Span]:
    """Where a JSON object states its version, or any object within it if `deep`."""
    depth = 0
    for token in re.finditer(r'"(version|softwareVersion)"\s*:\s*"([^"]*)"|"(?:[^"\\]|\\.)*"|[{}\[\]]', text):
        if token[1] and (depth == 1 or deep):
            yield token.span(2)
        depth += (token[0] in "{[") - (token[0] in "}]")


def statements(name: str, text: str) -> list[Span]:
    """Where a manifest states the version of its project."""
    base = Path(name).name
    if base in TABLES:
        return list(in_tables(text, TABLES[base]))
    if base in OBJECTS:
        return list(in_object(text, deep=base == "server.json"))
    if base in LINES:
        found = list(groups(LINES[base], text))
        return found if base == "conf.py" else found[:1]
    return []


def as_stated(name: str, version: str) -> str:
    """A version in the form that a manifest can state."""
    return re.match(r"[\d.]*\d", version)[0] if Path(name).name in NUMBERS_ONLY else version


def read(path: Path) -> str:
    """The text of a file with its own line ends."""
    with path.open(encoding="utf-8", newline="") as file:
        return file.read()


def tracked(root: Path) -> list[str]:
    """The files of the project, without what it takes from others."""
    listed = subprocess.run(["git", "ls-files", "-z"], cwd=root, check=True, capture_output=True, text=True)
    names = [name for name in listed.stdout.split("\0") if name and (root / name).is_file()]
    return [name for name in names if not FOREIGN.intersection(Path(name).parts[:-1])]


def stated(root: Path) -> Iterator[tuple[str, str]]:
    """The manifests at the root, each with the version that it states."""
    for name in KNOWN:
        if (root / name).is_file():
            text = read(root / name)
            for start, end in statements(name, text):
                yield name, text[start:end]


def current(root: Path) -> str | None:
    """The version of the project before the release."""
    for _, version in sorted(stated(root), key=lambda statement: statement[0] in NUMBERS_ONLY):
        return version.removeprefix("v")
    command = ["git", "describe", "--tags", "--abbrev=0", "--match", "v[0-9]*"]
    tag = subprocess.run(command, cwd=root, check=False, capture_output=True, text=True)
    return tag.stdout.strip().removeprefix("v") or None


def listed(root: Path) -> Iterator[tuple[str, str | None]]:
    """The other files that name the version, each with the text around it if one is given."""
    config = root / "meerkat.toml"
    table = tomllib.loads(read(config)).get("version", {}) if config.is_file() else {}
    for entry in table.get("files", []):
        yield (entry, None) if isinstance(entry, str) else (entry["path"], entry["text"])


def fill(text: str, version: str) -> str:
    """A listed text with a version in it."""
    major, minor = version.split(".")[:2]
    values = {"version": version, "minor": f"{major}.{minor}", "major": major}
    return re.sub(r"\{(version|minor|major)\}", lambda name: values[name[1]], text)


def renamed(name: str, text: str, old: str, new: str, around: str | None) -> str:
    """A listed file with each mention of the old version changed."""
    if around is not None:
        if fill(around, old) not in text:
            raise Refused(f"{name} does not have the text {fill(around, old)!r}.")
        return text.replace(fill(around, old), fill(around, new))
    mention = rf"(?<![\d.]){re.escape(old)}(?!\d|\.\d)"
    if not re.search(mention, text) and not re.search(MACRO, text):
        raise Refused(f"{name} does not name the version {old}.")
    numbers = dict(zip(("MAJOR", "MINOR", "PATCH"), re.findall(r"\d+", new)))
    text = re.sub(MACRO, lambda macro: macro[1] + numbers[macro[2]], text)
    return re.sub(mention, lambda _: new, text)


def replaced(text: str, spans: list[Span], new: str) -> str:
    """A text with the same words in several places."""
    for start, end in sorted(spans, reverse=True):
        text = text[:start] + new + text[end:]
    return text


def own_entries(name: str, text: str, old: str, crates: set[str]) -> Iterator[Span]:
    """Where a lock file has the old version of a package of this project."""
    base = Path(name).name
    for found in re.finditer(LOCKED[base].format(old=re.escape(old)), text, re.MULTILINE):
        if base != "Cargo.lock" or found[1] in crates:
            yield found.span(found.re.groups)


def own_path_dependencies(root: Path, name: str, text: str, old: str) -> Iterator[Span]:
    """Where a Cargo.toml asks for the old version of another crate of this project."""
    wanted = rf'\bversion\s*=\s*"[=^~]?({re.escape(old)})"'
    for line in re.finditer(r"^\s*[\w-]+\s*=\s*\{.*\bpath\s*=\s*\"([^\"]+)\".*$", text, re.MULTILINE):
        inside = os.path.normpath(root / Path(name).parent / line[1])
        if Path(inside).is_relative_to(root) and (found := re.search(wanted, line[0])):
            yield line.start() + found.start(1), line.start() + found.end(1)


def rewritten(root: Path, old: str, new: str, date: str) -> dict[str, str]:
    """The new text of each file that changes."""
    names = [name for name in tracked(root) if Path(name).name in (*KNOWN, *LOCKED)]
    before = {name: read(root / name) for name in names}
    manifests = [text for name, text in before.items() if Path(name).name == "Cargo.toml"]
    crates = {tomllib.loads(text).get("package", {}).get("name") for text in manifests}
    after = {}
    for name, text in before.items():
        if Path(name).name in LOCKED:
            spans = list(own_entries(name, text, old, crates))
        else:
            spans = [span for span in statements(name, text) if text[slice(*span)] == as_stated(name, old)]
        if Path(name).name == "Cargo.toml":
            spans += own_path_dependencies(root, name, text, old)
        after[name] = replaced(text, spans, as_stated(name, new))
        if name in DATES:
            after[name] = replaced(after[name], list(groups(DATES[name], after[name])), date)
    for name, around in listed(root):
        before.setdefault(name, read(root / name))
        after[name] = renamed(name, after.get(name, before[name]), old, new, around)
    return {name: text for name, text in after.items() if text != before[name]}


def changelog(root: Path, *options: str) -> None:
    """Run towncrier if the project has a configuration for it."""
    config = root / "pyproject.toml"
    inside = config.is_file() and "towncrier" in tomllib.loads(read(config)).get("tool", {})
    if inside or (root / "towncrier.toml").is_file():
        command = [sys.executable, "-m", "towncrier", "build", *options]
        if subprocess.run(command, cwd=root, check=False).returncode:
            raise Refused("towncrier cannot build the changelog.")


def faults(root: Path, version: str) -> Iterator[str]:
    """What disagrees with the version of the project."""
    for name, other in stated(root):
        if other != as_stated(name, version):
            yield f"{name} states the version {other}, not {version}."
    for name, around in listed(root):
        try:
            text = read(root / name)
            if renamed(name, text, version, version, around) != text:
                yield f"{name} has a macro with another version than {version}."
        except (OSError, Refused) as fault:
            yield str(fault)


def main() -> int:
    """Prepare a release, or check that one can be prepared."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("version", nargs="?")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--date", type=datetime.date.fromisoformat)
    chosen = parser.parse_args()
    if chosen.check == (chosen.version is not None):
        parser.error("give a version or --check")
    top = subprocess.run(["git", "rev-parse", "--show-toplevel"], check=True, capture_output=True, text=True)
    root = Path(top.stdout.rstrip("\n"))
    old = current(root)
    try:
        if chosen.check:
            found = list(faults(root, old)) if old else []
            for fault in found:
                print(f"::error::{fault}" if "GITHUB_ACTIONS" in os.environ else fault)
            changelog(root, "--draft", "--version", old or "0.0.0")
            return 1 if found else 0
        new = chosen.version.removeprefix("v")
        if not re.fullmatch(VERSION, new):
            raise Refused(f"{chosen.version} is no version.")
        if new == old:
            raise Refused(f"The project states the version {new} already.")
        if old and (found := list(faults(root, old))):
            raise Refused("\n".join(found))
        date = (chosen.date or datetime.datetime.now(datetime.UTC).date()).isoformat()
        texts = rewritten(root, old, new, date) if old else {}
        for name, text in texts.items():
            with (root / name).open("w", encoding="utf-8", newline="") as file:
                file.write(text)
            print(f"{name}: {old} -> {new}")
        changelog(root, "--yes", "--version", new, "--date", date)
    except Refused as fault:
        print(fault, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
