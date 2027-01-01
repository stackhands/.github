"""A small Sphinx site for a stackhands tool whose README is its manual.

    python3 branding/scaffold_docs.py NAME CHECKOUT

Writes docs/conf.py, docs/index.md (the README between its docs:start
marker and the stackhands block), a page for each of COMPAT.md and
RELEASING.md that exists, docs/requirements.txt and .github/workflows/pages.yml,
then runs sync.py for the logos, README table and navbar entry. Links in
the included part of the README must be absolute.
"""

import json
import os
import re
import subprocess
import sys

try:
    import yaml
except ImportError:  # pragma: no cover - optional outside validate job
    yaml = None

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

INDEX = '''# {name}

```{{image}} _static/logo-light.svg
:alt: {name}
:width: 420px
:class: light-only
```

```{{image}} _static/logo-dark.svg
:alt: {name}
:width: 420px
:class: dark-only
```

```{{include}} ../README.md
:start-after: <!-- docs:start -->
:end-before: <!-- stackhands:begin -->
```

```{{toctree}}
:hidden:
:maxdepth: 1

{pages}
```
{more}
'''

PAGES_YML = '''name: pages
# Build the documentation with warnings as errors; on main, publish it to
# __DOCS_YAML__
on:
  push:
    branches: [main]
  pull_request:
permissions:
  contents: read
concurrency:
  group: pages-${{ github.ref }}
  cancel-in-progress: true
jobs:
  build:
    runs-on: ubuntu-latest
    timeout-minutes: 20
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false
      - uses: actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0 # v7.1.0
        with:
          python-version: "3.14"
      - run: python -m pip install -r docs/requirements.txt
      - run: python -m sphinx -W -b html docs docs/_build/html
__EXTRA__      - uses: actions/upload-pages-artifact@fc324d3547104276b827a68afc52ff2a11cc49c9 # v5.0.0
        if: github.event_name == 'push' && github.ref == 'refs/heads/main'
        with:
          path: docs/_build/html
          include-hidden-files: true
  deploy:
    if: github.event_name == 'push' && github.ref == 'refs/heads/main'
    needs: build
    runs-on: ubuntu-latest
    timeout-minutes: 10
    permissions:
      pages: write
      id-token: write
    environment:
      name: github-pages
      url: ${{ steps.deployment.outputs.page_url }}
    steps:
      - id: deployment
        uses: actions/deploy-pages@368f82528645a54fb793d4d04e342629a3f51346 # v5.0.0
'''

ZIG_DOCS = '''      - uses: mlugg/setup-zig@d1434d08867e3ee9daa34448df10607b98908d29 # v2.2.1
        with:
          version: 0.17.1
      - run: zig build docs --prefix zig-out && cp -r zig-out/docs docs/_build/html/api
'''

REQUIREMENTS = """Sphinx==8.2.3
myst-parser==5.1.0
shibuya==2025.12.13
sphinx-copybutton==0.5.2
sphinx-sitemap==2.9.1
"""


_SAFE = re.compile(r"^[A-Za-z0-9._:/-]+$")


def require_safe(label, value):
    if not isinstance(value, str) or not _SAFE.fullmatch(value):
        raise SystemExit(f"refusing unsafe {label}")
    return value


def tool(name):
    import sync
    return next(t for t in sync.tools() if t["name"] == name)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as handle:
        handle.write(text)


def render_conf(name, docs, repo):
    return f'''"""Sphinx configuration for the {name} documentation."""

project = {json.dumps(name)}
author = {json.dumps(name + " developers")}
copyright = {json.dumps("Copyright (c) " + name + " developers")}

extensions = ["myst_parser", "sphinx_copybutton", "sphinx_sitemap"]
myst_enable_extensions = ["colon_fence", "deflist"]
myst_heading_anchors = 3
exclude_patterns = ["_build", "_extra"]

html_theme = "shibuya"
html_title = {json.dumps(name)}
templates_path = ["_templates"]
html_static_path = ["_static"]
html_extra_path = ["_extra"]
html_css_files = ["stackhands.css"]
html_favicon = "_static/favicon.svg"
html_baseurl = {json.dumps(docs)}
html_copy_source = False
html_show_sourcelink = False
sitemap_url_scheme = "{{link}}"
html_theme_options = {{
    "github_url": {json.dumps(repo)},
    "accent_color": "teal",
    "dark_code": True,
    "show_ai_links": False,
    "light_logo": "_static/logo-light.svg",
    "dark_logo": "_static/logo-dark.svg",
    "nav_links": [
        # stackhands:begin
        # stackhands:end
    ],
}}
html_context = {{
    "source_type": "github",
    "source_user": "stackhands",
    "source_repo": {json.dumps(name)},
    "source_version": "main",
    "source_docs_path": "/docs/",
}}
'''


def render_pages(docs, extra):
    if yaml is not None:
        quoted = yaml.safe_dump(docs, default_style='"').strip()
    else:
        quoted = json.dumps(docs, ensure_ascii=True)
    if "\n" in quoted:
        raise SystemExit("refusing docs value that does not fit one YAML scalar")
    return PAGES_YML.replace("__DOCS_YAML__", quoted).replace("__EXTRA__", extra)


def main(name, checkout):
    name = require_safe("name", name)
    t = tool(name)
    docs_url = require_safe("docs", t["docs"])
    repo = require_safe("repo", t["repo"])
    docs = os.path.join(checkout, "docs")
    pages = []
    for src, page, _title in (("COMPAT.md", "compat", "Compatibility"), ("RELEASING.md", "releasing", "Releasing")):
        if os.path.exists(os.path.join(checkout, src)):
            write(os.path.join(docs, page + ".md"), f"```{{include}} ../{src}\n```\n")
            pages.append(page)
    zig_api = name == "zig-common"
    more = ("\nThe Zig API reference, generated by `zig build docs` from the doc comments, is at "
            f"[api/]({docs_url}api/).\n") if zig_api else ""
    write(os.path.join(docs, "conf.py"), render_conf(name, docs_url, repo))
    write(os.path.join(docs, "index.md"), INDEX.format(name=name, pages="\n".join(pages), more=more))
    write(os.path.join(docs, "requirements.txt"), REQUIREMENTS)
    write(os.path.join(checkout, ".github", "workflows", "pages.yml"),
          render_pages(docs_url, ZIG_DOCS if zig_api else ""))
    subprocess.run(
        [
            sys.executable,
            os.path.join(HERE, "sync.py"),
            name,
            checkout,
            "--static",
            "docs/_static",
            "--templates",
            "docs/_templates",
            "--sync-css",
            "--sync-analytics",
            "--extra",
            "docs/_extra",
        ],
        check=True,
    )


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
