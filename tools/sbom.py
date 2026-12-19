#!/usr/bin/env python3
"""Write a deterministic CycloneDX 1.6 SBOM for any stackhands Zig release binary.

A static Zig binary carries no package metadata, so the SBOM is built from
what went into it: the Zig dependencies pinned in build.zig.zon, the Zig
toolchain, and the musl C library Zig links in statically. The output is
deterministic for the same inputs (no clock, no random serial number).

    sbom.py --binary dist/eb-keep-logs-0.4.0-x86_64-linux-musl \
            --zon build.zig.zon --zig 0.17.1 --commit 38b8fe5... \
            --name eb-keep-logs --repo stackhands/eb-keep-logs > x.cdx.json
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import uuid
from urllib.parse import quote

GITHUB = re.compile(r'^git\+https://github\.com/([\w.-]+/[\w.-]+?)(?:\.git)?(?:\?ref=([^#]+))?#(.+)$')
DEP_HEAD = re.compile(r'\.(\w+)\s*=\s*\.\{')
URL_RE = re.compile(r'\.url\s*=\s*"([^"]+)"')
HASH_RE = re.compile(r'\.hash\s*=\s*"([^"]+)"')


def _brace_block(text, open_brace_idx):
    depth = 0
    in_str = False
    esc = False
    for i in range(open_brace_idx, len(text)):
        ch = text[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        else:
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return text[open_brace_idx + 1 : i], i + 1
    return None, len(text)


def _strip_comments(text):
    out = []
    in_str = False
    esc = False
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if in_str:
            out.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            i += 1
        elif ch == '"':
            in_str = True
            out.append(ch)
            i += 1
        elif ch == "/" and i + 1 < n and text[i + 1] == "/":
            nl = text.find("\n", i)
            if nl == -1:
                break
            i = nl
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def zon_field(text, field):
    clean = _strip_comments(text)
    m = re.search(r'^\s*\.' + field + r'\s*=\s*"([^"]+)"', clean, re.M)
    if m:
        return m.group(1)
    # Zig 0.14+ enum-literal `.name = .foo_bar,`
    m = re.search(r'^\s*\.' + field + r'\s*=\s*\.([A-Za-z0-9_]+)', clean, re.M)
    if m:
        return m.group(1).replace("_", "-")
    raise SystemExit(f"build.zig.zon has no .{field}")


def dependencies(text):
    clean = _strip_comments(text)
    start = re.search(r'\.dependencies\s*=\s*\.\{', clean)
    if not start:
        return []
    body, _ = _brace_block(clean, start.end() - 1)
    if body is None:
        return []
    deps = []
    pos = 0
    while pos < len(body):
        m = DEP_HEAD.search(body, pos)
        if not m:
            break
        name = m.group(1)
        entry, pos = _brace_block(body, m.end() - 1)
        if entry is None:
            break
        um = URL_RE.search(entry)
        hm = HASH_RE.search(entry)
        if not um or not hm:
            continue
        url, zhash = um.group(1), hm.group(1)
        gm = GITHUB.match(url)
        if not gm:
            raise SystemExit(f"dependency {name}: cannot name {url} as a package URL")
        repo, tag, commit = gm.groups()
        hashes = None
        if re.fullmatch(r'[0-9a-f]{40}', commit):
            # A tag in the same URL is movable. The fragment commit is the identity.
            ref = commit
            version = commit
            hashes = [{"alg": "SHA-1", "content": commit}]
        elif tag and re.fullmatch(r'v\d.*', tag):
            ref = tag
            version = tag[1:]
        elif re.fullmatch(r'v\d.*', commit or ""):
            ref = commit
            version = commit[1:]
        else:
            ref = tag or commit
            version = ref[1:] if re.fullmatch(r'v\d.*', ref) else ref
        encoded = quote(ref, safe="")
        purl = f"pkg:github/{repo}@{encoded}"
        properties = [{"name": "zig:package-hash", "value": zhash}]
        if tag:
            properties.append({"name": "git:tag", "value": tag})
        dep = {
            "type": "library",
            "bom-ref": purl,
            "name": repo.split("/")[1],
            "version": version,
            "purl": purl,
            "externalReferences": [{"type": "vcs", "url": f"https://github.com/{repo}"}],
            "properties": properties,
        }
        if hashes is not None:
            dep["hashes"] = hashes
        deps.append(dep)
    return deps


def sbom(binary, zon_text, zig, commit, *, name=None, repo=None, license_id="MIT", target=None):
    version = zon_field(zon_text, "version")
    pkg_name = name or zon_field(zon_text, "name")
    pkg_repo = repo or f"stackhands/{pkg_name}"
    with binary.open("rb") as fh:
        digest = hashlib.file_digest(fh, "sha256").hexdigest()
    if target is None:
        prefix = f"{pkg_name}-{version}-"
        target = binary.name.split(prefix, 1)[-1] if prefix in binary.name else "linux-musl"
    props = [
        {"name": "file", "value": binary.name},
        {"name": "target", "value": target},
        {"name": "commit", "value": commit},
    ]
    if re.fullmatch(r'[0-9a-f]{40}', commit):
        me = f"pkg:github/{pkg_repo}@{quote(commit, safe='')}"
        props.append({"name": "zig:package-version", "value": version})
    else:
        me = f"pkg:github/{pkg_repo}@v{quote(version, safe='')}"
    deps = dependencies(zon_text)
    musl = {
        "type": "library",
        "bom-ref": "musl-libc",
        "name": "musl",
        "description": f"C library linked statically, as bundled with Zig {zig}",
        "externalReferences": [{"type": "website", "url": "https://musl.libc.org/"}],
        "licenses": [{"license": {"id": "MIT"}}],
    }
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.6",
        "serialNumber": f"urn:uuid:{uuid.uuid5(uuid.NAMESPACE_URL, me + '#' + digest)}",
        "version": 1,
        "metadata": {
            "component": {
                "type": "application",
                "bom-ref": me,
                "name": pkg_name,
                "version": version,
                "purl": me,
                "hashes": [{"alg": "SHA-256", "content": digest}],
                "licenses": [{"license": {"id": license_id}}],
                "externalReferences": [{"type": "vcs", "url": f"https://github.com/{pkg_repo}"}],
                "properties": props,
            },
            "tools": {"components": [{
                "type": "application",
                "name": "zig",
                "version": zig,
                "externalReferences": [{"type": "website", "url": "https://ziglang.org/"}],
            }]},
        },
        "components": deps + [musl],
        "dependencies": [
            {"ref": me, "dependsOn": [d["bom-ref"] for d in deps] + ["musl-libc"]},
        ],
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--binary", required=True, type=Path)
    p.add_argument("--zon", required=True, type=Path)
    p.add_argument("--zig", required=True)
    p.add_argument("--commit", required=True)
    p.add_argument("--name", default=None, help="Component name (defaults to build.zig.zon .name)")
    p.add_argument("--repo", default=None, help="GitHub owner/repo (defaults to stackhands/<name>)")
    p.add_argument("--license", default="MIT", dest="license_id", help="SPDX license identifier")
    p.add_argument("--target", default=None, help="Override target triple metadata")
    a = p.parse_args(argv)
    doc = sbom(
        a.binary,
        a.zon.read_text(encoding="utf-8"),
        a.zig,
        a.commit,
        name=a.name,
        repo=a.repo,
        license_id=a.license_id,
        target=a.target,
    )
    json.dump(doc, sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
