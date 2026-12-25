# Scripts of the shared workflows

A workflow fetches this folder at its own commit and runs the scripts in the checkout of the calling repository.
`python3 -m unittest discover -s scripts` tests them.

| Script | What it does |
|---|---|
| `policy/workflows.sh` | Audits the workflows and actions with zizmor, by `policy/zizmor.yml` or by the zizmor file of the repository |
| `policy/lockfiles.sh` | Compares each `Cargo.lock` with the advisories, bans and sources of the nearest `deny.toml` beside or above it |
| `policy/commits.sh` | Checks that the new commits follow Conventional Commits, by `cog.toml` |
| `docs/links.sh inside SITE` | Checks that each link within a built manual leads to a page and to a place in it |
| `docs/links.sh outside SITE` | Checks that each other site that the manual names answers |
| `release/prepare.py VERSION` | Gives every file of a project the version of its next release, and writes the changelog from its fragments |
| `release/prepare.py --check` | Checks that every file states the same version, and that the changelog can be built |
| `release/check.py TAG [NOTES]` | Checks a tag before its release, and writes its section of `CHANGELOG.md` to the file `NOTES` |
| `release/files.sh TAG FILES OUT` | Writes the bill of materials of a release to the folder `OUT`, and an archive of the sources to `FILES` if that folder is empty |

`lockfiles.sh` runs the checks in `DENY_CHECKS`, which are `advisories bans sources` by default.
It leaves out each lock file below a folder with the name `fixtures` or `testdata`, because those name old versions on purpose.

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

`links.sh inside` leaves out `404.html`, because a server shows that page at any address, and the lines of a Rust source, such as `lib.rs.html#3-14`, because a script of rustdoc looks them up in the browser.
`links.sh outside` leaves out the address of the manual itself, because the version there is the one before.
