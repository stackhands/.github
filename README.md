# stackhands/.github

Shared files for the stackhands organization and its sister projects: the workflows
that every repository calls, the release installer, and the branding sync.

## Workflows

A repository calls these workflows and keeps none of their steps. Each file begins with
the whole text of a caller. Pin the call to a commit of `main`.

| Workflow | What it does |
|---|---|
| `policy.yml` | Refuses large files in the history, actions without a pin, workflows without stated permissions, crates with an advisory, files that disagree about the version, a changelog that cannot be built, commits that are not Conventional Commits, and lock files that make no bill of materials. With `hooks: true` it runs the hooks of the repository, and with `fragments: true` it asks each pull request for a changelog entry |
| `docs.yml` | Builds the manual in the pixi environment `docs`, checks its links, publishes `main` on Cloudflare Pages, and waits until the public address serves that commit |
| `docs-pages.yml` | The same on GitHub Pages, or on both hosts from one build |
| `docs-branch.yml` | The same on the branch `gh-pages` |
| `docs-preview.yml` | Names the built manual of a pull request in a comment |
| `wheels.yml` | Builds the source distribution and the wheels of a Python package, and tests each of them by the settings in `pyproject.toml`. A package without compiled code gets one wheel with `pure: true` |
| `native.yml` | Builds the C library or the programs of a crate for each system, tries them, and packs them for the release |
| `context7-refresh.yml` | Asks Context7 to read the documentation again |
| `context7-docs.yml` | Publishes the documentation as Markdown on the branch `context7-docs` |
| `release-tag.yml` | Checks a tag before anything is built from it: `main` has it, every manifest states it, and `CHANGELOG.md` has its section |

Some steps are actions, and run in a workflow of the project.
A registry knows that workflow by its repository and file name.
The signed statements about a file name it too, and `gh attestation verify FILE --repo OWNER/NAME` looks for that name.

| Action | What it does |
|---|---|
| `.github/actions/release` | Publishes a tag on GitHub with its notes, the files that other jobs built, a CycloneDX 1.6 bill of materials, checksums, and signed statements about where they come from |
| `.github/actions/publish-crates` | Uploads the crates of a release to crates.io, skips the versions that it has already, and fails unless crates.io has each uploaded archive with the same SHA-256 digest |
| `.github/actions/publish-npm` | Uploads the npm packages of a release, and skips the versions that the registry has already |
| `.github/actions/verify-pypi` | Fails unless PyPI has every wheel and source distribution of a folder with the same SHA-256 digest |
| `.github/actions/beside` | Clones the repositories that a project expects beside its own folder |
| `.github/actions/tools` | Puts the scripts in `tools/` into `$SHARED_TOOLS`, for a script that needs the packages of the project |

`CONTRIBUTING.md` describes a contribution, and `RELEASING.md` the steps of a release.
Every project links both. `tools/README.md` describes the scripts. `python3 -m unittest discover -s scripts` tests
them, and needs zizmor, cargo-deny, cocogitto, lychee and pandoc.

A repository states its own exceptions in the usual files: `deny.toml`, `cog.toml`,
`.lycheeignore`, and `.github/zizmor.yml`. A repository with its own zizmor file passes
all audits of zizmor. Without one it passes `tools/policy/zizmor.yml`. The file
`.github/large-blobs.txt` names the large files that its history cannot lose any more.

## Installer

`scripts/install-stackhands.sh` installs one static Linux musl build from a
tool's GitHub release. It checks the asset's SHA-256 and requires GitHub
build provenance for that release tag. An archive can only install that
tool's own binaries.

## Branding

`branding/ecosystem.json` is the list of tools. `branding/sync.py` writes
logos, the README table, and the Sphinx navbar. `branding/scaffold_docs.py`
writes a small Shibuya site for a tool whose README is its manual.
