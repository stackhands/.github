# Changelog

<!-- towncrier release notes start -->

## [Unreleased]

### Fixed

- `links.sh outside` no longer stops at a link from the root of the site, such as `/llms.txt`.

## [0.2.1] - 2026-12-31

### Fixed

- Add release changelog sections for `0.2.0` and `0.2.1` so tag verification (`tools/release/check.py`) succeeds on tagged releases.

## [0.2.0] - 2026-12-31

### Added

- Self-hosted Atkinson Hyperlegible Next and JetBrains Mono WOFF2 fonts in `branding/scaffold_docs.py` and `branding/stackhands.css`, removing external Google Fonts and jsDelivr requests.
- Discovery and metadata scaffolding for StackHands docs sites: `color-scheme` meta tag, `robots.txt` with `Content-Signal`, `llms.txt`, Agent Skills v0.2.0 index (`/.well-known/agent-skills/index.json`), OpenPGP-signed `/.well-known/security.txt`, and `webmcp.js`.

### Fixed

- Localized Rust archives have stable member metadata even when the archiver writes timestamps by default. An unchanged build keeps the archive timestamp, and a failed build preserves the last complete archive.
- A Rust archive with localized symbols links into one shared library with another Rust archive. The linker stopped at the hidden symbol `DW.ref.rust_eh_personality`.
- Locate Cargo archives in the output path produced by newer Cargo releases.

## [0.1.0] - 2026-12-25

### Added

- Shared policy workflow (`policy.yml`) checking large files, workflow pinning and permissions, shared script drift (`shared_scripts.sh`), `cargo-deny` advisories, manifest/changelog version alignment (`prepare.py --check`), `prek` hooks, Conventional Commits, and CycloneDX SBOM generation via `meerkat`.
- Shared docs (`docs.yml`, `docs-pages.yml`, `docs-branch.yml`, `docs-preview.yml`, `context7-docs.yml`), native library/program (`native.yml`), wheel (`wheels.yml`), and release (`release-tag.yml`, `release`, `publish-crates`, `publish-npm`, `verify-pypi`) workflows and actions.
- Canonical `tools/native/meson_cargo_build.py` helper and `tools/release/prepare.py` release preparation script.
- Shared `CONTRIBUTING.md`, `RELEASING.md`, and `tools/README.md` guides.

