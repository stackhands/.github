#!/usr/bin/env python3
"""Tell whether a registry has the files of a folder, byte for byte.

    published.py pypi FOLDER [--index https://pypi.org] [--wait 60]
    published.py crates FOLDER [--index https://crates.io] [--wait 60]

Each wheel, source distribution or crate archive of FOLDER names a project and a version. The
registry tells the SHA-256 digest of each file of that version. A file that the registry lacks,
or has with another digest, is a fault. A registry needs some seconds after an upload, so the
question is asked again until the time is up.

For the crates FOLDER is the folder `package` of cargo. Since 1.93 `cargo publish` leaves the
archives in `tmp-crate` below it, and `cargo package` still puts its own beside that folder.
"""

import argparse
import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

Listing = dict[str, str] | None
AGENT = "stackhands-published (https://github.com/stackhands/.github)"


def page(url: str) -> dict | None:
    """The JSON document at an address, or None if the registry has nothing there."""
    request = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=30) as answer:
            return json.load(answer)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise


def distribution(path: Path) -> tuple[str, str]:
    """Project and version that the name of a wheel or source distribution states."""
    if path.name.endswith(".whl"):
        project, version = path.name.split("-")[:2]
    else:
        project, _, version = path.name.removesuffix(".tar.gz").rpartition("-")
    return project, version


def crate(path: Path) -> tuple[str, str]:
    """Crate and version that the name of an archive states. Both may hold a hyphen."""
    found = re.fullmatch(r"(.+?)-(\d+\.\d+\.\d+.*)\.crate", path.name)
    if not found:
        sys.exit(f"::error::{path.name} does not name a crate and its version.")
    return found[1], found[2]


def uploads(folder: Path) -> Path:
    """The folder below `package` in which this cargo left the archives that it uploaded."""
    newer = folder / "tmp-crate"
    return newer if any(newer.glob("*.crate")) else folder


def on_pypi(index: str, project: str, version: str) -> Listing:
    answer = page(f"{index}/pypi/{project}/{version}/json")
    return answer and {file["filename"]: file["digests"]["sha256"] for file in answer["urls"]}


def on_crates(index: str, project: str, version: str) -> Listing:
    answer = page(f"{index}/api/v1/crates/{project}/{version}")
    return answer and {f"{project}-{version}.crate": answer["version"]["checksum"]}


class Registry(NamedTuple):
    index: str
    patterns: tuple[str, ...]
    holds: str
    release: Callable[[Path], tuple[str, str]]
    listed: Callable[[str, str, str], Listing]


REGISTRIES = {
    "pypi": Registry(
        "https://pypi.org",
        ("*.whl", "*.tar.gz"),
        "no wheel and no source distribution",
        distribution,
        on_pypi,
    ),
    "crates": Registry("https://crates.io", ("*.crate",), "no crate archive", crate, on_crates),
}


def faults(folder: Path, registry: Registry, ask: Callable[[str, str], Listing], host: str) -> list[str]:
    files = sorted(path for pattern in registry.patterns for path in folder.glob(pattern))
    if not files:
        return [f"{folder} holds {registry.holds}."]
    found = []
    answers: dict[tuple[str, str], Listing] = {}
    for path in files:
        key = registry.release(path)
        if key not in answers:
            answers[key] = ask(*key)
        listing = answers[key]
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if listing is None:
            found.append(f"{host} has no version {key[1]} of {key[0]}, which {path.name} belongs to.")
        elif path.name not in listing:
            found.append(f"{host} has no file {path.name}.")
        elif listing[path.name] != digest:
            found.append(f"{path.name} has the digest {digest} here and {listing[path.name]} on {host}.")
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("registry", choices=sorted(REGISTRIES))
    parser.add_argument("folder", type=Path)
    parser.add_argument("--index", help="address of the registry")
    parser.add_argument("--wait", type=float, default=60, help="seconds to keep asking")
    options = parser.parse_args()
    registry = REGISTRIES[options.registry]
    folder = uploads(options.folder) if options.registry == "crates" else options.folder
    index = (options.index or registry.index).rstrip("/")
    host = urllib.parse.urlsplit(index).netloc

    end = time.monotonic() + options.wait
    while True:
        try:
            found = faults(folder, registry, lambda *release: registry.listed(index, *release), host)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, KeyError) as error:
            found = [f"{host} did not answer: {error}"]
        if not found or time.monotonic() >= end:
            break
        time.sleep(5)
    for fault in found:
        print(f"::error::{fault}")
    if not found:
        print(f"{host} has every file of {folder} with the same digest.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
