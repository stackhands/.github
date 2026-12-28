# Scripts of the shared workflows

A workflow fetches this folder at its own commit and runs the scripts in the checkout of the calling repository.
`python3 -m unittest discover -s scripts` tests them.

| Script | What it does |
|---|---|
| `policy/workflows.sh` | Audits the workflows and actions with zizmor, by `policy/zizmor.yml` or by the zizmor file of the repository |
| `policy/lockfiles.sh` | Compares each `Cargo.lock` with the advisories, bans and sources of the nearest `deny.toml` beside or above it |
| `policy/beside.sh FOLDER` | Clones the repositories that `BESIDE` lists into `FOLDER` |
| `policy/commits.sh` | Checks that the new commits follow Conventional Commits, by `cog.toml` |
| `policy/shared_scripts.sh` | Checks that any tracked file marked `# Source of truth: stackhands/.github/tools/<path>` matches that script byte-for-byte |
| `docs/links.sh inside SITE` | Checks that each link within a built manual leads to a page and to a place in it, and those of the README and the guides in `skills/` too |
| `docs/links.sh outside SITE` | Checks that each other site that these pages name answers |
| `docs/live.sh ADDRESS COMMIT` | Waits until `ADDRESS` serves the manual of `COMMIT`, which the build writes into `source-revision.txt` of the site |
| `docs/examples.py [--here] PAGE...` | Runs the examples of Org pages and compares what they print with the pages |
| `docs/markdown.sh OUT` | Writes the pages of the repository to the folder `OUT` as Markdown |
| `skills/run.py [--no-run] [--only NAME]` | Checks each guide in `skills/`, and runs its examples and scripts |
| `wheels/sdist.py SDIST PACKAGE` | Installs a source distribution and tests it as cibuildwheel tests a wheel |
| `wheels/exports.py WHEEL...` | Checks that each extension module exports its init function and nothing else |
| `native/library.sh OUT` | Builds the C library of the crate `LIBRARY` with cargo-c, and packs it in the folder `OUT` |
| `native/programs.sh OUT` | Builds the programs of the crates `PROGRAMS`, and packs them in the folder `OUT` |
| `native/meson_cargo_build.py` | Canonical Meson `custom_target` helper for building Rust C ABI crates with `cargo rustc`, handling toolchain-keyed targets, lock/offline detection, cross linkers, C++ runtime flags, separate cdylib/staticlib builds, reproducible archives and symbol localization |
| `install/capnp.sh` | Installs the Cap'n Proto compiler from the packages of the system |
| `runners.sh SYSTEMS` | Names the runner for each system, such as `linux-aarch64` |
| `release/prepare.py VERSION` | Gives every file of a project the version of its next release, and writes the changelog from its fragments |
| `release/prepare.py --check` | Checks that every file states the same version, and that the changelog can be built |
| `release/check.py TAG [NOTES]` | Checks a tag before its release, and writes its section of `CHANGELOG.md` to the file `NOTES` |
| `release/gather.sh TAG PARTS FILES` | Puts the files of all artifacts below `PARTS` into the folder `FILES`, and packs each folder among them. Without any file it packs the sources |
| `release/published.py pypi FOLDER` | Tells whether PyPI has every wheel and source distribution of `FOLDER` with the same SHA-256 digest. It asks again for a minute, as a registry needs some seconds after an upload |
| `release/published.py crates FOLDER` | Tells the same about crates.io and the crate archives that `cargo publish` left in `FOLDER`, the folder `package` of cargo, or in `tmp-crate` below it |

Some scripts need the packages of the project.
The action `tools` puts this folder into `$SHARED_TOOLS`, and the project calls them from there:

```yaml
- uses: stackhands/.github/.github/actions/tools@<commit> # main
- run: uv run python "$SHARED_TOOLS/skills/run.py"
```

A crate that compiles Cap'n Proto schemas needs the compiler `capnp` wherever it is built.
The workflow `native` has the scripts in `$SHARED_TOOLS`, and cibuildwheel fetches the one script:

```yaml
with:
  library: <crate>
  before: bash "$SHARED_TOOLS/install/capnp.sh"
```

```toml
[tool.cibuildwheel]
before-all = "curl -fsSL --retry 5 -o /tmp/capnp.sh https://raw.githubusercontent.com/stackhands/.github/<commit>/tools/install/capnp.sh && bash /tmp/capnp.sh"
```

The `curl` of the manylinux images is older than `--retry-all-errors` and refuses it.
The script goes to a file first, because a pipe into `bash` hides a failed download.

`lockfiles.sh` runs the checks in `DENY_CHECKS`, which are `advisories bans sources` by default.
Lock files below a folder with the name `fixtures` or `testdata` name old versions on purpose, and the script leaves them out.

`commits.sh` reads the commit before the new ones from `BASE`.
Without it, or after a forced push, only the last commit is new.
The subject that `git revert` writes passes.

`prepare.py` runs before a version bump.
Cocogitto calls it from `cog.toml`, and uv fetches it with the towncrier that it needs:

```toml
pre_bump_hooks = [
  "uv run -q https://raw.githubusercontent.com/stackhands/.github/<commit>/tools/release/prepare.py {{version}}",
]
```

It knows the usual manifests and lock files.
The table `[version]` in `meerkat.toml` lists the pages and headers that also name the version.

A server shows `404.html` at any address, and a script of rustdoc looks up the lines of a Rust source, such as `lib.rs.html#3-14`, in the browser.
`links.sh inside` leaves out both.
The address of the manual itself still has the version before.
`links.sh inside` looks up such a link in the new version, and `links.sh outside` leaves it out.
