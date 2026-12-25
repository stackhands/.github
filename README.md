# stackhands/.github

Shared files for the stackhands organization and its sister projects: the workflows
that every repository calls, the release installer, the branding sync, and the
CycloneDX SBOM helper.

## Workflows

A repository calls these workflows and keeps none of their steps. Each file begins with
the whole text of a caller. Pin the call to a commit of `main`.

| Workflow | What it does |
|---|---|
| `policy.yml` | Refuses large files in the history, actions without a pin, workflows without stated permissions, crates with an advisory, and commits that are not Conventional Commits |
| `docs.yml` | Builds the manual in the pixi environment `docs`, checks its links, and publishes `main` on Cloudflare Pages |
| `docs-pages.yml` | The same on GitHub Pages |
| `docs-branch.yml` | The same on the branch `gh-pages` |
| `docs-preview.yml` | Names the built manual of a pull request in a comment |
| `changelog-draft.yml` | Drafts the changelog from its fragments |

`tools/README.md` describes their scripts. `python3 -m unittest discover -s scripts` tests
them, and needs zizmor, cargo-deny, cocogitto and lychee.

A repository states its own exceptions in the usual files: `deny.toml`, `cog.toml`,
`.lycheeignore`, and `.github/zizmor.yml`. A repository with its own zizmor file passes
all audits of zizmor. Without one it passes `tools/policy/zizmor.yml`.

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
