# stackhands/.github

Shared files for the stackhands organization: the release installer, the
branding sync, and the CycloneDX SBOM helper.

## Installer

`scripts/install-stackhands.sh` installs one static Linux musl build from a
tool's GitHub release. It checks the asset's SHA-256 and requires GitHub
build provenance for that release tag. An archive can only install that
tool's own binaries.

## Branding

`branding/ecosystem.json` is the list of tools. `branding/sync.py` writes
logos, the README table, and the Sphinx navbar. `branding/scaffold_docs.py`
writes a small Shibuya site for a tool whose README is its manual.

## SBOM

`tools/sbom.py` writes a CycloneDX 1.6 SBOM for a Zig release binary from
`build.zig.zon`. A forty-character commit in a dependency URL is the package
identity; a tag on the same URL is recorded beside it.
