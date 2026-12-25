# Contributing

Bug reports, fixes, tests and pages for the manual are welcome.
This guide holds for every project that calls the shared workflows.
The `CONTRIBUTING.md` of a project says how to build and check that project.

Report a security problem as the `SECURITY.md` of the project describes, not in a public issue.

## Send a change

1. Branch from `develop`, or from `main` where the project has no `develop`.
2. Change one thing in each commit, and add a test that fails without the change.
3. Write each message as a [Conventional Commit](https://www.conventionalcommits.org/), such as `fix(input): read a tab in a key`.
   `cog.toml` lists the types of the project.
4. Say what a user notices in a changelog fragment, if the project collects them.
5. Run the checks of the project, then open a pull request.

## Changelog fragments

A fragment is a small file that [towncrier](https://towncrier.readthedocs.io/) joins to `CHANGELOG.md` at the next release.
The table `[tool.towncrier]` in `towncrier.toml` or `pyproject.toml` states the folder and the kinds.
The name is `NUMBER.KIND.md` for a change with an issue or a pull request, and `+NAME.KIND.md` for one without.

```sh
towncrier create --content "Read a tab in a key." +tab-in-key.fixed.md
towncrier build --draft --version next
```

A project without fragments takes its changelog from the commit messages, so write them for its users.

## What the workflow `policy` checks

| Check | On your machine |
|---|---|
| No large file is in the history. Its size limit is in `.github/workflows/policy.yml` | |
| Each action has the commit that it is pinned to, and each workflow states its permissions | `zizmor .` |
| No lock file names a crate with an advisory, without a reason in `deny.toml` | `cargo deny check` |
| Every file states the same version, and the changelog can be built | |
| A pull request has a changelog entry, where the project asks for one | `towncrier check` |
| The hooks of the project pass, where it has some | `prek run --all-files` |
| Each new commit is a Conventional Commit | `cog check --from-latest-tag` |
| The lock files and manifests make a bill of materials | `meerkat export-sbom` |

`tools/README.md` describes the scripts behind these checks, and `RELEASING.md` the way to a release.
