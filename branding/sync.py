"""Write or verify the shared stackhands branding in one tool's checkout.

    python3 branding/sync.py NAME CHECKOUT [--static DIR] [--templates DIR] [--sync-css] [--sync-analytics] [--check]

- branding/logo/: mark, dark mark, light and dark wordmarks, favicon;
- DIR (a docs static directory, relative to CHECKOUT), if given: the same files;
- --sync-css: also copy branding/stackhands.css into DIR;
- --templates DIR (or auto-detected docs/source/_templates or docs/_templates
  when --sync-analytics is passed): write Shibuya partials/extra-head.html
  (preserving existing head entries via antics markers) and partials/site-foot.html
  with Antics analytics and TurtleTech attribution;
- README.md: the block between the stackhands markers, a table of every tool
  with its docs and repository, the tool itself marked;
- every *.md under docs/ that holds the README markers: the same table;
- every *.py under docs/ that holds the ecosystem markers: the Shibuya
  "stackhands" navbar entry listing the portal and the other tools;
- --check: do not modify files; print any drifted files and exit 1 if drift exists.

ecosystem.json is the one list of tools, links and jobs.
"""

import argparse
import hashlib
import html
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import logos  # noqa: E402

BEGIN, END = "<!-- stackhands:begin -->", "<!-- stackhands:end -->"
ANTICS_BEGIN, ANTICS_END = "<!-- antics:begin -->", "<!-- antics:end -->"
SOTA_BEGIN, SOTA_END = "<!-- stackhands-sota:begin -->", "<!-- stackhands-sota:end -->"
PY_BEGIN, PY_END = "# stackhands:begin", "# stackhands:end"
PORTAL_URL = "https://supersurf.rgoswami.me/"
PORTAL_SUMMARY = "Hands-on HPC guide and side-by-side comparison of stackhands against stock EasyBuild, EESSI and Slurm"
AGENT_SKILLS_SCHEMA = "https://schemas.agentskills.io/discovery/0.2.0/schema.json"
DEFAULT_SECURITY_CONTACT = "mailto:security@turtletech.us"
DEFAULT_SECURITY_EXPIRES = "2027-12-31T23:59:59Z"
DEFAULT_PGP_FPR = "74B1F67D8E43A94A755407689CCCE36402CB49A6"
DEFAULT_CONTENT_SIGNAL = "ai-train=yes, search=yes, ai-input=yes"

SITE_FOOT_HTML = """<footer class="sy-foot">
  <div class="sy-foot-inner sy-container mx-auto">
    <div
      style="
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        gap: 0.5rem;
        margin-bottom: 1.5rem;
        color: var(--sy-c-text-weak);
        font-size: 0.9em;
      "
    >
      <div
        style="
          display: flex;
          flex-wrap: wrap;
          justify-content: center;
          gap: 1rem;
          align-items: center;
        "
      >
        {# Antics #}
        <span style="display: inline-flex; align-items: center; gap: 0.3em">
          <svg
            xmlns="http://www.w3.org/2000/svg"
            width="1em"
            height="1em"
            viewBox="0 0 24 24"
            fill="currentColor"
            aria-hidden="true"
          >
            <path d="M7,20H4V4h3V20z M14,20h-3V12h3V20z M21,20h-3V8h3V20z" />
          </svg>
          <span
            >Analytics by
            <a
              href="https://antics.turtletech.us/"
              target="_blank"
              rel="noopener noreferrer"
              style="color: inherit; text-decoration: underline"
              >Antics</a
            ></span
          >
        </span>

        {# TurtleTech #}
        <span style="display: inline-flex; align-items: center; gap: 0.3em">
          <span>provided by</span>
          <span style="display: inline-flex; align-items: center; gap: 0.3em">
            <svg
              xmlns="http://www.w3.org/2000/svg"
              width="1.2em"
              height="1.2em"
              viewBox="0 0 64 64"
              aria-hidden="true"
            >
              <g fill-rule="evenodd">
                <ellipse cx="32" cy="11" fill="#80D25B" rx="7" ry="9" />
                <path
                  fill="#80D25B"
                  d="M20.302104,46 C20.302104,46 17.1330329,55.8812548 20.6828149,59.7817355 C24.232597,63.6822162 26.8008673,63.215359 26.8008673,53.7414927 C26.8008673,44.2676263 20.302104,46 20.302104,46 Z"
                />
                <path
                  fill="#80D25B"
                  d="M38.302104,46 C38.302104,46 35.1330329,55.8812548 38.6828149,59.7817355 C42.232597,63.6822162 44.8008673,63.215359 44.8008673,53.7414927 C44.8008673,44.2676263 38.302104,46 38.302104,46 Z"
                  transform="matrix(-1 0 0 1 81.8 0)"
                />
                <path
                  fill="#80D25B"
                  d="M20.6227767,21.2218684 C20.6227767,21.2218684 13.956214,15.3844007 10.091955,16.0534044 C6.22769598,16.722408 6,22.2124633 6,23.9992899 C6,25.7861165 7.78917398,37.3159836 9.78726488,36.4967476 C11.7853558,35.6775115 13.7411938,27.959322 13.7411938,27.959322 15.6510232,30.2287702 18.609193,30.4630388"
                />
                <path
                  fill="#80D25B"
                  d="M57.6227767,21.2218684 C57.6227767,21.2218684 50.956214,15.3844007 47.091955,16.0534044 C43.227696,16.722408 43,22.2124633 43,23.9992899 C43,25.7861165 44.789174,37.3159836 46.7872649,36.4967476 C48.7853558,35.6775115 50.7411938,27.959322 50.7411938,27.959322 52.6510232,30.2287702 55.609193,30.4630388"
                  transform="matrix(-1 0 0 1 100.623 0)"
                />
                <path
                  fill="#BD7575"
                  stroke="#595959"
                  stroke-linecap="round"
                  stroke-width="2"
                  d="M32,53 C40.836556,53 48,44.4934102 48,34 C48,23.5065898 46.6814044,17 32,17 C17.3185956,17 16,23.5065898 16,34 C16,44.4934102 23.163444,53 32,53 Z"
                />
                <polygon
                  fill="#BD7575"
                  stroke="#595959"
                  stroke-linecap="round"
                  stroke-width="2"
                  points="32 22 38.928 26 38.928 34 32 38 25.072 34 25.072 26"
                />
                <path
                  stroke="#595959"
                  stroke-linecap="round"
                  stroke-width="2"
                  d="M30,8 C28.8954305,8 28,8.8954305 28,10"
                />
                <path
                  stroke="#595959"
                  stroke-linecap="round"
                  stroke-width="2"
                  d="M36,8 C34.8954305,8 34,8.8954305 34,10"
                  transform="matrix(-1 0 0 1 70 0)"
                />
                <path
                  stroke="#595959"
                  stroke-linecap="round"
                  stroke-width="2"
                  d="M32.1194396 38.1881507L32.1194396 52.4125899M32.0164956 21.7467197L32.0164956 17M25.2141026 26.0041506L17.737148 23.0721126M25.1254173 34.1534318L16.7659494 38.8876521"
                />
                <path
                  stroke="#595959"
                  stroke-linecap="round"
                  stroke-width="2"
                  d="M46.2141026,26.0041506 L38.737148,23.0721126"
                  transform="matrix(-1 0 0 1 84.951 0)"
                />
                <path
                  stroke="#595959"
                  stroke-linecap="round"
                  stroke-width="2"
                  d="M47.1254173,34.1534318 L38.7659494,38.8876521"
                  transform="matrix(-1 0 0 1 85.891 0)"
                />
              </g>
            </svg>
            <a
              href="https://turtletech.us/"
              target="_blank"
              rel="noopener noreferrer"
              style="color: inherit; text-decoration: underline"
              >TurtleTech ehf</a
            >
          </span>
        </span>
      </div>
    </div>

    <div class="sy-foot-reserved md:flex justify-between items-center">
      {% include "components/foot-copyright.html" %} {% include
      "partials/foot-socials.html" %}
    </div>
  </div>
</footer>
"""


_TOKEN_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_HTTPS_RE = re.compile(r"^https://[A-Za-z0-9._:/-]+$")
_TOOLS = None


def _reject_controls(value, where):
    if isinstance(value, str):
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
            raise SystemExit(f"ecosystem.json {where} contains a control character")
    elif isinstance(value, list):
        for item in value:
            _reject_controls(item, where)
    elif isinstance(value, dict):
        for key, item in value.items():
            _reject_controls(key, where)
            _reject_controls(item, where)


def load_tools(path):
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, list):
        raise SystemExit("ecosystem.json must be a list")
    _reject_controls(data, path)
    return data


def tools():
    global _TOOLS
    if _TOOLS is None:
        _TOOLS = load_tools(os.path.join(HERE, "ecosystem.json"))
    return _TOOLS


def _json_string(value):
    if not isinstance(value, str):
        raise SystemExit("ecosystem.json field is not a string")
    return json.dumps(value, ensure_ascii=True)


def _md_cell(value):
    text = html.escape(str(value), quote=True)
    return text.replace("|", "\\|").replace("`", "\\`")


def _https(value, label):
    if not isinstance(value, str) or not _HTTPS_RE.fullmatch(value):
        raise SystemExit(f"refusing unsafe {label}")
    return value


def tool_entry(name):
    return next((t for t in tools() if t["name"] == name), None)


def antics_head_block(name):
    entry = tool_entry(name) or {}
    token = entry.get("antics_token")
    token_attr = ""
    if token:
        if not isinstance(token, str) or not _TOKEN_RE.fullmatch(token):
            raise SystemExit(f"refusing unsafe antics token for {name}")
        token_attr = f' data-token="{html.escape(token, quote=True)}"'
    return "\n".join([
        ANTICS_BEGIN,
        f'<script defer src="https://antics-api.turtletech.us/antics.js"{token_attr}></script>',
        "<script>window.antics=window.antics||{event:function(){}};document.addEventListener('click',function(e){var a=e.target.closest('a');if(a&&a.hostname&&a.hostname!==location.hostname)antics.event('Outbound Link',{url:a.href});});</script>",
        ANTICS_END,
    ])


def _docs_base(name):
    entry = tool_entry(name) or {}
    docs = entry.get("docs")
    if docs:
        return _https(docs, "docs").rstrip("/") + "/"
    return f"https://stackhands.github.io/{name}/"


def sota_head_block(name):
    docs_url = html.escape(_docs_base(name), quote=True)
    return "\n".join([
        SOTA_BEGIN,
        '<meta name="color-scheme" content="light dark">',
        f'<link rel="alternate" type="text/markdown" href="{docs_url}llms.txt">',
        f'<link rel="service-doc" type="application/json" href="{docs_url}.well-known/agent-skills/index.json">',
        (
            '<script defer src="'
            "{% if pathto is defined %}{{ pathto('_static/stackhands-webmcp.js', 1) }}"
            f"{{% else %}}{docs_url}_static/stackhands-webmcp.js{{% endif %}}"
            '"></script>'
        ),
        SOTA_END,
    ])


def _upsert_marked_block(existing, begin, end, block):
    updated = replace_between(existing, begin, end, block)
    if updated is not None:
        return updated
    if not existing:
        return block + "\n"
    return existing.rstrip("\n") + "\n" + block + "\n"


WEBFONTS_HTML = """{%- if pathto is defined -%}
<link rel="preload" href="{{ pathto('_static/fonts/atkinson-hyperlegible-next-latin-wght-normal.woff2', 1) }}" as="font" type="font/woff2" crossorigin>
{%- endif -%}
"""


def write_analytics_templates(name, templates_dir, check=False, drifted=None):
    if drifted is None:
        drifted = []
    partials_dir = os.path.join(templates_dir, "partials")
    head_path = os.path.join(partials_dir, "extra-head.html")
    if os.path.isfile(head_path):
        with open(head_path, encoding="utf-8") as handle:
            existing = handle.read()
    else:
        existing = ""
    updated = _upsert_marked_block(existing, ANTICS_BEGIN, ANTICS_END, antics_head_block(name))
    updated = _upsert_marked_block(updated, SOTA_BEGIN, SOTA_END, sota_head_block(name))
    _sync_text(head_path, updated, check, drifted)
    webfonts_path = os.path.join(partials_dir, "webfonts.html")
    _sync_text(webfonts_path, WEBFONTS_HTML, check, drifted)
    foot_path = os.path.join(partials_dir, "site-foot.html")
    _sync_text(foot_path, SITE_FOOT_HTML, check, drifted)


def _sync_bytes(path, expected, check, drifted):
    existing = None
    if os.path.isfile(path):
        with open(path, "rb") as handle:
            existing = handle.read()
    if existing == expected:
        return
    if check:
        drifted.append(path)
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(expected)


def write_fonts_and_webmcp(static_dir, check=False, drifted=None):
    if drifted is None:
        drifted = []
    fonts_src = os.path.join(HERE, "fonts")
    fonts_dst = os.path.join(static_dir, "fonts")
    if os.path.isdir(fonts_src):
        for fname in sorted(os.listdir(fonts_src)):
            src_path = os.path.join(fonts_src, fname)
            if not os.path.isfile(src_path):
                continue
            with open(src_path, "rb") as handle:
                _sync_bytes(os.path.join(fonts_dst, fname), handle.read(), check, drifted)
    webmcp_src = os.path.join(HERE, "stackhands-webmcp.js")
    if os.path.isfile(webmcp_src):
        with open(webmcp_src, encoding="utf-8") as handle:
            _sync_text(os.path.join(static_dir, "stackhands-webmcp.js"), handle.read(), check, drifted)


def robots_txt_content(name):
    docs_url = _docs_base(name)
    return (
        "User-agent: *\n"
        "Allow: /\n"
        f"Content-Signal: {DEFAULT_CONTENT_SIGNAL}\n\n"
        f"Sitemap: {docs_url}sitemap.xml\n"
    )


def site_summary_txt_content(name):
    entry = tool_entry(name) or {}
    docs_url = _docs_base(name)
    repo_url = _https(entry.get("repo", f"https://github.com/stackhands/{name}"), "repo")
    job = str(entry.get("job", f"{name} documentation.")).strip()
    return (
        f"# {name}\n\n"
        f"> {job}\n\n"
        "## Documentation\n\n"
        f"- [Documentation]({docs_url})\n"
        f"- [Source Repository]({repo_url})\n"
        f"- [Agent Skills Manifest]({docs_url}.well-known/agent-skills/index.json)\n"
        f"- [Security Policy]({docs_url}.well-known/security.txt)\n"
        f"- [Stack Guide (supersurf)]({PORTAL_URL})\n"
    )


def skill_md_content(name):
    entry = tool_entry(name) or {}
    docs_url = _docs_base(name)
    repo_url = _https(entry.get("repo", f"https://github.com/stackhands/{name}"), "repo")
    job = str(entry.get("job", f"{name} documentation.")).strip()
    desc = json.dumps(job, ensure_ascii=True)
    return (
        "---\n"
        f"name: {name}\n"
        f"description: {desc}\n"
        "---\n\n"
        f"# {name}\n\n"
        f"{job}\n\n"
        "## Resources\n\n"
        f"- Documentation: {docs_url}\n"
        f"- Summary (`llms.txt`): {docs_url}llms.txt\n"
        f"- Source repository: {repo_url}\n"
        f"- Ecosystem guide: {PORTAL_URL}\n"
    )


def agent_skills_index_content(name, skill_md_text):
    entry = tool_entry(name) or {}
    docs_url = _docs_base(name)
    job = str(entry.get("job", f"{name} documentation.")).strip()
    digest = "sha256:" + hashlib.sha256(skill_md_text.encode("utf-8")).hexdigest()
    payload = {
        "$schema": AGENT_SKILLS_SCHEMA,
        "skills": [
            {
                "name": name,
                "type": "skill-md",
                "description": job,
                "url": f"{docs_url}.well-known/agent-skills/{name}/SKILL.md",
                "digest": digest,
            }
        ],
    }
    return json.dumps(payload, indent=2, ensure_ascii=True) + "\n"


def security_txt_body(name, *, contact=DEFAULT_SECURITY_CONTACT, expires=DEFAULT_SECURITY_EXPIRES, pgp_fpr=DEFAULT_PGP_FPR):
    docs_url = _docs_base(name)
    lines = [
        f"Contact: {contact}",
        f"Expires: {expires}",
    ]
    if pgp_fpr:
        lines.append(f"Encryption: openpgp4fpr:{pgp_fpr}")
    lines.extend([
        "Preferred-Languages: en",
        f"Canonical: {docs_url}.well-known/security.txt",
    ])
    return "\n".join(lines) + "\n"


def _extract_clearsigned_body(text):
    marker = "-----BEGIN PGP SIGNED MESSAGE-----"
    sig = "-----BEGIN PGP SIGNATURE-----"
    if marker not in text or sig not in text:
        return None
    after = text.split(marker, 1)[1].lstrip("\r\n")
    body_part = after.split(sig, 1)[0]
    lines = body_part.splitlines()
    idx = 0
    while idx < len(lines) and (not lines[idx].strip() or ":" in lines[idx]):
        if not lines[idx].strip():
            idx += 1
            break
        idx += 1
    payload = "\n".join(lines[idx:]).strip()
    return payload + "\n" if payload else None


def clearsign_security_txt(body, *, pgp_fpr=DEFAULT_PGP_FPR, mode="auto"):
    if mode == "off":
        return body
    cmd = [
        "gpg",
        "--batch",
        "--no-tty",
        "--yes",
        "--pinentry-mode",
        "cancel",
        "--digest-algo",
        "SHA512",
        "--clearsign",
    ]
    if pgp_fpr:
        cmd.extend(["--local-user", pgp_fpr])
    try:
        proc = subprocess.run(
            cmd,
            input=body.encode("utf-8"),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        if mode == "require":
            raise SystemExit(f"gpg clearsign failed: {exc}") from exc
        return body
    if proc.returncode == 0 and b"-----BEGIN PGP SIGNATURE-----" in proc.stdout:
        return proc.stdout.decode("utf-8")
    if mode == "require":
        err = proc.stderr.decode("utf-8", errors="replace").strip()
        raise SystemExit(f"gpg clearsign failed: {err}")
    return body


def write_sota_extra(name, extra_dir, check=False, drifted=None, sign_mode="auto"):
    if drifted is None:
        drifted = []
    _sync_text(os.path.join(extra_dir, ".nojekyll"), "", check, drifted)
    _sync_text(os.path.join(extra_dir, "robots.txt"), robots_txt_content(name), check, drifted)
    _sync_text(os.path.join(extra_dir, "llms.txt"), site_summary_txt_content(name), check, drifted)

    skill_text = skill_md_content(name)
    skill_path = os.path.join(extra_dir, ".well-known", "agent-skills", name, "SKILL.md")
    index_path = os.path.join(extra_dir, ".well-known", "agent-skills", "index.json")
    _sync_text(skill_path, skill_text, check, drifted)
    _sync_text(index_path, agent_skills_index_content(name, skill_text), check, drifted)

    sec_path = os.path.join(extra_dir, ".well-known", "security.txt")
    expected_body = security_txt_body(name)
    if os.path.isfile(sec_path):
        with open(sec_path, encoding="utf-8") as handle:
            existing = handle.read()
        signed_body = _extract_clearsigned_body(existing)
        if signed_body == expected_body:
            if sign_mode != "off":
                return
        elif existing == expected_body and sign_mode != "require":
            if check:
                return
            signed = clearsign_security_txt(expected_body, mode=sign_mode)
            if signed != existing:
                _sync_text(sec_path, signed, check, drifted)
            return
    if check:
        drifted.append(sec_path)
        return
    sec_text = clearsign_security_txt(expected_body, mode=sign_mode)
    _sync_text(sec_path, sec_text, check, drifted)


def readme_block(name):
    rows = []
    for t in tools():
        docs = _https(t["docs"], "docs")
        if t["name"] == name:
            label = f"**{_md_cell(t['name'])}**"
        else:
            label = f"[{_md_cell(t['name'])}]({_https(t['repo'], 'repo')})"
        rows.append(f"| {label} | {_md_cell(t['job'])} | [docs]({docs}) |")
    return "\n".join([
        BEGIN,
        "## Part of stackhands",
        "",
        f"{name} is one of the [stackhands](https://github.com/stackhands) tools for building, installing "
        "and maintaining an HPC software stack with EasyBuild on top of EESSI. "
        f"See [supersurf.rgoswami.me]({PORTAL_URL}) for the full stack walkthrough and comparison with stock EasyBuild, EESSI and Slurm.",
        "",
        "| Tool | Job | Docs |",
        "|---|---|---|",
        *rows,
        END,
    ])


def nav_block(name, indent):
    pad = " " * indent
    lines = [
        f"{pad}{PY_BEGIN} (generated by stackhands/.github branding/sync.py)",
        f"{pad}{{",
        f'{pad}    "title": "stackhands",',
        f'{pad}    "children": [',
        f"{pad}        {{",
        f'{pad}            "title": {_json_string("Stack guide (supersurf)")},',
        f'{pad}            "url": {_json_string(PORTAL_URL)},',
        f'{pad}            "summary": {_json_string(PORTAL_SUMMARY)},',
        f"{pad}        }},",
    ]
    for t in tools():
        if t["name"] == name:
            continue
        lines += [
            f"{pad}        {{",
            f'{pad}            "title": {_json_string(t["name"])},',
            f'{pad}            "url": {_json_string(t["docs"])},',
            f'{pad}            "summary": {_json_string(t["job"])},',
            f"{pad}        }},",
        ]
    lines += [f"{pad}    ],", f"{pad}}},", f"{pad}{PY_END}"]
    return "\n".join(lines)


def logo_files(name):
    glyph, desc = logos.TOOLS[name]
    return {
        "mark.svg": logos.mark(name, glyph, desc, logos.LIGHT, logos.LIGHT["tile"]),
        "mark-dark.svg": logos.mark(name, glyph, desc, logos.DARK, logos.DARK["tile"]),
        "logo-light.svg": logos.wordmark(name, glyph, desc, logos.LIGHT, "light"),
        "logo-dark.svg": logos.wordmark(name, glyph, desc, logos.DARK, "dark"),
        "favicon.svg": logos.favicon(name, glyph, logos.LIGHT),
    }


def _sync_text(path, expected, check, drifted):
    existing = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            existing = handle.read()
    if existing == expected:
        return
    if check:
        drifted.append(path)
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(expected)


def write_logos(name, dest, check=False, drifted=None):
    if drifted is None:
        drifted = []
    for fname, text in logo_files(name).items():
        _sync_text(os.path.join(dest, fname), text, check, drifted)


def replace_between(text, begin, end, block):
    pattern = re.compile(r"^[ \t]*" + re.escape(begin) + r".*?" + re.escape(end) + r"[^\n]*", re.S | re.M)
    if not pattern.search(text):
        return None
    return pattern.sub(lambda _m: block, text, count=1)


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("name", help="Tool name from branding/ecosystem.json")
    parser.add_argument("checkout", help="Path to the tool repository checkout")
    parser.add_argument("--static", default=None, help="Docs static directory relative to checkout")
    parser.add_argument("--templates", default=None, help="Docs templates directory relative to checkout")
    parser.add_argument("--extra", default=None, help="Docs extra directory (robots.txt, llms.txt, .well-known/) relative to checkout")
    parser.add_argument(
        "--security-txt-sign",
        choices=("auto", "off", "require"),
        default="auto",
        help="OpenPGP clearsign mode for .well-known/security.txt",
    )
    parser.add_argument("--sync-css", action="store_true", help="Also sync branding/stackhands.css, self-hosted fonts, and WebMCP into --static")
    parser.add_argument("--sync-analytics", action="store_true", help="Also sync Shibuya Antics analytics and SOTA head templates")
    parser.add_argument("--check", action="store_true", help="Check for drift without modifying files")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)
    name, checkout = args.name, args.checkout
    drifted = []

    if name in logos.TOOLS:
        write_logos(name, os.path.join(checkout, "branding", "logo"), check=args.check, drifted=drifted)
        if args.static:
            write_logos(name, os.path.join(checkout, args.static), check=args.check, drifted=drifted)
    if args.static and args.sync_css:
        css_src = os.path.join(HERE, "stackhands.css")
        with open(css_src, encoding="utf-8") as handle:
            css_text = handle.read()
        static_dest = os.path.join(checkout, args.static)
        _sync_text(os.path.join(static_dest, "stackhands.css"), css_text, args.check, drifted)
        write_fonts_and_webmcp(static_dest, check=args.check, drifted=drifted)
    if args.extra is not None:
        write_sota_extra(
            name,
            os.path.join(checkout, args.extra),
            check=args.check,
            drifted=drifted,
            sign_mode=args.security_txt_sign,
        )
    if args.sync_analytics or args.templates is not None:
        templates = args.templates
        if templates is None:
            for candidate in ("docs/source/_templates", "docs/_templates"):
                if os.path.isfile(os.path.join(checkout, os.path.dirname(candidate), "conf.py")):
                    templates = candidate
                    break
        if templates is not None:
            write_analytics_templates(
                name, os.path.join(checkout, templates), check=args.check, drifted=drifted
            )

    readme = os.path.join(checkout, "README.md")
    with open(readme, encoding="utf-8") as handle:
        text = handle.read()
    new = replace_between(text, BEGIN, END, readme_block(name))
    if new is None:
        new = text.rstrip("\n") + "\n\n" + readme_block(name) + "\n"
    _sync_text(readme, new, args.check, drifted)

    docs_dir = os.path.join(checkout, "docs")
    if os.path.isdir(docs_dir):
        for root, _dirs, files in os.walk(docs_dir):
            for f in sorted(files):
                path = os.path.join(root, f)
                if f.endswith(".md"):
                    with open(path, encoding="utf-8") as handle:
                        text = handle.read()
                    new = replace_between(text, BEGIN, END, readme_block(name))
                    if new is not None:
                        _sync_text(path, new, args.check, drifted)
                    continue
                if not f.endswith(".py"):
                    continue
                with open(path, encoding="utf-8") as handle:
                    text = handle.read()
                found = re.search(r"^([ \t]*)" + re.escape(PY_BEGIN), text, re.M)
                if not found:
                    continue
                new = replace_between(text, PY_BEGIN, PY_END, nav_block(name, len(found.group(1))))
                if new is not None:
                    _sync_text(path, new, args.check, drifted)

    if args.check and drifted:
        for path in drifted:
            print(f"drift: {path}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
