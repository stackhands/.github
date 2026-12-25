#!/usr/bin/env python3
"""Tell whether an index has the distributions of a folder, byte for byte.

    pypi.py FOLDER [--index https://pypi.org] [--wait 60]

Each wheel and source distribution of FOLDER names a project and a version. The index lists
the files of that version with their SHA-256 digests. A file that the index lacks, or has with
another digest, is a fault. An index needs some seconds after an upload, so the question is
asked again until the time is up.
"""

import argparse
import hashlib
import json
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path

Listing = dict[str, str] | None


def release(path: Path) -> tuple[str, str]:
    """Project and version that the name of a distribution states."""
    if path.name.endswith(".whl"):
        project, version = path.name.split("-")[:2]
    else:
        project, _, version = path.name.removesuffix(".tar.gz").rpartition("-")
    return project, version


def listed(index: str, project: str, version: str) -> Listing:
    """Digest of each file that the index has for a version, or None if it has no such version."""
    request = urllib.request.Request(
        f"{index.rstrip('/')}/pypi/{project}/{version}/json",
        headers={"User-Agent": "stackhands-verify-pypi", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as answer:
            files = json.load(answer)["urls"]
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise
    return {file["filename"]: file["digests"]["sha256"] for file in files}


def faults(folder: Path, ask: Callable[[str, str], Listing]) -> list[str]:
    files = sorted([*folder.glob("*.whl"), *folder.glob("*.tar.gz")])
    if not files:
        return [f"{folder} holds no wheel and no source distribution."]
    found = []
    answers: dict[tuple[str, str], Listing] = {}
    for path in files:
        key = release(path)
        if key not in answers:
            answers[key] = ask(*key)
        listing = answers[key]
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if listing is None:
            found.append(f"The index has no version {key[1]} of {key[0]}, which {path.name} belongs to.")
        elif path.name not in listing:
            found.append(f"The index has no file {path.name}.")
        elif listing[path.name] != digest:
            found.append(f"{path.name} has the digest {digest} here and {listing[path.name]} in the index.")
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--index", default="https://pypi.org")
    parser.add_argument("--wait", type=float, default=60, help="seconds to keep asking")
    options = parser.parse_args()

    end = time.monotonic() + options.wait
    while True:
        try:
            found = faults(options.folder, lambda project, version: listed(options.index, project, version))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, KeyError) as error:
            found = [f"The index did not answer: {error}"]
        if not found or time.monotonic() >= end:
            break
        time.sleep(5)
    for fault in found:
        print(f"::error::{fault}")
    if not found:
        print(f"The index has every distribution of {options.folder} with the same digest.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
