#!/usr/bin/env python3
"""Run the examples of Org pages, and compare what they print.

    python examples.py [--here] PAGE...

The `python` blocks of a page run in turn and share their names. A page starts in an empty
folder, which gets each block with `:tangle NAME` as the file NAME, or with `--here` in the
current folder. A program from `examples/` that a page includes runs with
`cargo run --example`.

An `example` block right after an example is what that example prints. `:eval no` in the
header leaves a block out. A page without an example is a fault, so that a renamed language
does not end its checks.
"""

import argparse
import contextlib
import io
import os
import re
import shlex
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

BLOCK = re.compile(
    r"^[ \t]*#\+(?:begin_(?P<kind>\w+)(?P<header>[^\n]*)\n(?P<body>.*?)^[ \t]*#\+end_(?P=kind)"
    r"|include:[ \t]*(?P<include>[^\n]*))",
    re.IGNORECASE | re.MULTILINE | re.DOTALL,
)
# Org puts a comma before a line of a block that starts with * or #+.
COMMA = re.compile(r"^([ \t]*),(,*(?:\*|#\+))", re.MULTILINE)
TANGLE = re.compile(r":tangle\s+(\S+)")


def blocks(page: Path) -> list[tuple[int, str, str, str]]:
    """The line, the kind, the header and the body of each block and include."""
    text = page.read_text(encoding="utf-8")
    found = []
    for match in BLOCK.finditer(text):
        line = text.count("\n", 0, match.start()) + 1
        if match["include"] is not None:
            found.append((line, "include", match["include"], ""))
        else:
            body = COMMA.sub(r"\1\2", match["body"])
            found.append((line, match["kind"].lower(), match["header"].strip(), body))
    return found


def run_python(code: str, where: str, names: dict) -> str:
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        exec(compile(code, where, "exec"), names)
    return printed.getvalue()


def run_program(page: Path, header: str, root: Path) -> str | None:
    """What an included program prints, or None if the page includes something else."""
    target = (page.parent / shlex.split(header)[0]).resolve()
    if not target.is_file():
        raise FileNotFoundError(target)
    if target.parent != root / "examples":
        return None
    command = ["cargo", "run", "--quiet", "--example", target.stem]
    return subprocess.run(command, cwd=root, check=True, stdout=subprocess.PIPE, text=True).stdout


def lines(text: str) -> list[str]:
    return [line.rstrip() for line in text.strip("\n").splitlines()]


def check(page: Path, root: Path) -> tuple[int, int]:
    """Run a page. Returns the number of its examples and of its faults."""
    names: dict = {"__name__": "__main__"}
    examples = faults = 0
    found = blocks(page)
    for _, kind, header, body in found:
        if kind == "src" and header.split()[:1] != ["python"] and (name := TANGLE.search(header)):
            Path(name[1]).write_text(body, encoding="utf-8")
    for index, (line, kind, header, body) in enumerate(found):
        where = f"{page.relative_to(root)}:{line}"
        try:
            if kind == "include":
                printed = run_program(page, header, root)
            elif kind == "src" and header.split()[:1] == ["python"] and ":eval no" not in header:
                printed = run_python(body, where, names)
            else:
                continue
            if printed is None:
                continue
            examples += 1
            _, after, _, shown = found[index + 1] if index + 1 < len(found) else (0, "", "", "")
            if after == "example" and lines(printed) != lines(shown):
                raise ValueError(f"the page shows\n{shown}but the example prints\n{printed}")
            print(f"{where}: ok", flush=True)
        except Exception:
            faults += 1
            print(f"{where}: FAILED\n{traceback.format_exc()}", flush=True)
    if not examples and not faults:
        faults = 1
        print(f"{page.relative_to(root)}: no example to run", flush=True)
    return examples, faults


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("pages", nargs="+", type=Path, metavar="PAGE")
    parser.add_argument("--here", action="store_true", help="run in the current folder")
    args = parser.parse_args()
    top = ["git", "rev-parse", "--show-toplevel"]
    root = Path(subprocess.run(top, check=True, stdout=subprocess.PIPE, text=True).stdout.strip())
    examples = faults = 0
    for page in [page.resolve() for page in args.pages]:
        if args.here:
            ran, failed = check(page, root)
        else:
            with tempfile.TemporaryDirectory() as empty:
                os.chdir(empty)
                ran, failed = check(page, root)
                os.chdir(root)
        examples += ran
        faults += failed
    print(f"{examples} example(s), {faults} fault(s)")
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())
