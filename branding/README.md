# stackhands branding and shared tooling

One source for the logos, cross-links, deterministic Zig SBOMs, and release installation across the stackhands tools.

- `branding/ecosystem.json`: every tool, its repository, documentation site, job, license, and release metadata.
- `branding/logos.py`: the tool logos, one family in the style of the eb-stack mark: a mark on a tile, light and dark wordmarks, a favicon.
- `branding/sync.py NAME CHECKOUT [--static DIR] [--templates DIR] [--sync-css] [--sync-analytics] [--check]`: writes a tool's logos to `branding/logo/` (and `DIR`), optional Shibuya `partials/extra-head.html` and `partials/site-foot.html` Antics analytics templates (using `antics_token` from `ecosystem.json` for path-scoped `stackhands.github.io/<repo>` sites), the table of tools between the `stackhands:begin`/`end` markers in its README and docs pages, and the "stackhands" navbar entry in its Sphinx `conf.py`. Pass `--check` to verify there is no drift without modifying files.
- `branding/scaffold_docs.py NAME CHECKOUT`: a small Shibuya site for a tool whose README is its manual, with a GitHub Pages workflow.
- `tools/sbom.py`: parameterized deterministic CycloneDX 1.6 SBOM generator for any stackhands Zig release binary (`--binary`, `--zon`, `--zig`, `--commit`, optional `--name`, `--repo`, `--license`).
- `scripts/install-stackhands.sh`: downloads verified static Linux releases (`x86_64` or `aarch64`) for one or all stackhands tools with mandatory `SHA256SUMS` verification (`--dry-run` previews without downloading). `--version TOOL=TAG` with `--sha256 TOOL=HEX` pins a release and the digest of its asset, and the script refuses a mismatch; with `gh` on `PATH` it also runs `gh attestation verify` and installs nothing when that fails, and `--require-attestation` makes a missing `gh` fatal.

After a change to `branding/ecosystem.json` or `branding/logos.py`, run `branding/sync.py` in each checkout (and verify with `--check`) and commit there.
