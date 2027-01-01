# stackhands branding and shared tooling

One source for the logos, cross-links, and release installation across the stackhands tools.

- `branding/ecosystem.json`: every tool, its repository, documentation site, job, license, and release metadata.
- `branding/logos.py`: the tool logos, one family in the style of the eb-stack mark: a mark on a tile, light and dark wordmarks, a favicon.
- `branding/fonts/` and `branding/stackhands.css`: self-hosted OFL-1.1 variable WOFF2 files for Atkinson Hyperlegible Next and JetBrains Mono (no Google Fonts or jsDelivr requests) plus shared Shibuya styling.
- `branding/stackhands-webmcp.js`: read-only W3C WebMCP tool registration (`get_documentation_overview`, `list_documentation_pages`, `get_current_page_sections`).
- `branding/sync.py NAME CHECKOUT [--static DIR] [--templates DIR] [--extra DIR] [--sync-css] [--sync-analytics] [--check]`: writes a tool's logos to `branding/logo/` (and `DIR`), optional self-hosted fonts + `stackhands.css` + `stackhands-webmcp.js` (`--sync-css`), optional Shibuya `partials/extra-head.html` (with `<meta name="color-scheme" content="light dark">`, discovery links, WebMCP, and Antics) and `partials/site-foot.html`, optional SOTA discovery artifacts under `--extra` (`robots.txt` with `Content-Signal`, `llms.txt`, Agent Skills v0.2.0 manifest with SHA-256 digest, and RFC 9116 PGP-clearsigned `security.txt`), the README table between `stackhands:begin`/`end`, and the "stackhands" navbar entry in Sphinx `conf.py`. Pass `--check` to verify there is no drift without modifying files.
- `branding/scaffold_docs.py NAME CHECKOUT`: a small Shibuya site for a tool whose README is its manual, with self-hosted fonts, WebMCP, SOTA discovery artifacts, and a GitHub Pages workflow.
- `scripts/install-stackhands.sh`: downloads one exact static Linux musl release (`x86_64` or `aarch64`) for one or all stackhands tools, checks its SHA-256, and checks GitHub build provenance for that release tag (`--dry-run` previews without downloading). `--version TOOL=TAG` with `--sha256 TOOL=HEX` pins a release and the digest of its asset. `gh attestation verify` must name that tag; without `gh` the install stops unless a digest pin is set, and `--require-attestation` makes a missing `gh` fatal either way. An archive may only install that tool's own binaries.

After a change to `branding/ecosystem.json` or `branding/logos.py`, run `branding/sync.py` in each checkout (and verify with `--check`) and commit there.
