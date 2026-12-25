#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["pefile==2024.8.26"]
# ///
"""Checks that each extension module in a wheel exports its init function and nothing else.

    exports.py WHEEL...

Two modules in one process can otherwise take each other's functions of the same name. The init
function is PyInit_NAME, or PyModExport_NAME since Python 3.15 (PEP 793). The program nm reads
the files of Linux and macOS.
"""

import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

MODULE = re.compile(r"(\w+)(\.cpython-[^/]*\.so|\.abi3t?\.so|(\.[^/]*)?\.pyd)")


def exports(path):
    if path.suffix == ".pyd":
        import pefile

        table = getattr(pefile.PE(data=path.read_bytes()), "DIRECTORY_ENTRY_EXPORT", None)
        return {(symbol.name or b"").decode() for symbol in table.symbols} if table else set()
    apple = sys.platform == "darwin"
    options = ["-gU"] if apple else ["-D", "--defined-only"]
    listed = subprocess.run(["nm", *options, path], check=True, capture_output=True, text=True)
    names = {line.split()[-1] for line in listed.stdout.splitlines() if line.strip()}
    return {name.removeprefix("_") if apple else name for name in names}


def main(*wheels):
    faults = [] if wheels else ["there is no wheel"]
    for wheel in map(Path, wheels):
        with tempfile.TemporaryDirectory() as folder, zipfile.ZipFile(wheel) as archive:
            modules = [name for name in archive.namelist() if MODULE.fullmatch(Path(name).name)]
            if not modules:
                faults.append(f"{wheel.name} has no extension module")
            for name in modules:
                found = exports(Path(archive.extract(name, folder)))
                own = MODULE.fullmatch(Path(name).name)[1]
                print(f"{wheel.name}: {name} exports {' '.join(sorted(found)) or 'nothing'}")
                if found not in ({f"PyInit_{own}"}, {f"PyModExport_{own}"}):
                    faults.append(f"{name} in {wheel.name} does not export its init function alone")
    for fault in faults:
        print(f"::error::{fault}.")
    return bool(faults)


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
