# Changelog

<!-- towncrier release notes start -->

## [Unreleased]

### Fixed

- The release guide distinguishes a tag pattern from a requirement for independent approval.

- Localized Rust archives have stable member metadata even when the archiver writes timestamps by default. An unchanged build keeps the archive timestamp, and a failed build preserves the last complete archive.
- A Rust archive with localized symbols links into one shared library with another Rust archive. The linker stopped at the hidden symbol `DW.ref.rust_eh_personality`.

## [0.1.0] - 2026-12-25

### Added

- Shared policy workflow (`policy.yml`) checking large files, workflow pinning and permissions, shared script drift (`shared_scripts.sh`), `cargo-deny` advisories, manifest/changelog version alignment (`prepare.py --check`), `prek` hooks, Conventional Commits, and CycloneDX SBOM generation via `meerkat`.
- Shared docs (`docs.yml`, `docs-pages.yml`, `docs-branch.yml`, `docs-preview.yml`, `context7-docs.yml`), native library/program (`native.yml`), wheel (`wheels.yml`), and release (`release-tag.yml`, `release`, `publish-crates`, `publish-npm`, `verify-pypi`) workflows and actions.
- Canonical `tools/native/meson_cargo_build.py` helper and `tools/release/prepare.py` release preparation script.
- Shared `CONTRIBUTING.md`, `RELEASING.md`, and `tools/README.md` guides.

