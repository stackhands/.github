# Releasing

A release is a signed tag `vX.Y.Z` on `main`.
This guide holds for every project that calls the shared workflows.
The `RELEASING.md` or `CONTRIBUTING.md` of a project says what else its releases need.

## Steps

1. Merge what the release has into `main`:

   ```sh
   git switch main
   git merge --no-ff develop
   ```

   Some repositories take changes to `main` from pull requests only.
   There the release gets a branch, and `branch_whitelist` in `cog.toml` lists `chore/release-*`:

   ```sh
   git switch -c chore/release-X.Y.Z origin/main
   ```

2. Change the sentences that describe the previous release, in a commit of their own.
   Numbers move in the next step.
3. Make the release commit and its tag:

   ```sh
   cog bump --auto
   ```

   Cocogitto takes the version from the commits since the last tag.
   `cog bump --auto --dry-run` only prints it, and `cog bump --version X.Y.Z` sets another one.
   The hook in `cog.toml` runs [`prepare.py`](tools/release/prepare.py).
   It gives every manifest, lock file and listed page the new version, and writes the section of `CHANGELOG.md` from the fragments.
4. Push `main`.
   A release branch goes into `main` with a merge commit once its checks pass, so that `main` has the tagged commit.
5. Sign the tag, and push it:

   ```sh
   git tag -s -f vX.Y.Z -m "NAME X.Y.Z" 'vX.Y.Z^{}'
   git push origin vX.Y.Z
   ```

6. If the project has the environment `release`, its workflow waits for a reviewer.
   Check that the run belongs to the tag, then approve it.
7. Check the release.
   It has the files, a bill of materials with the ending `.cdx.json`, and `SHA256SUMS`.
   This command checks where a file was built:

   ```sh
   gh attestation verify FILE --repo OWNER/NAME
   ```

8. If the release is a draft, publish it.
   Where the repository has immutable releases, nobody can change its files after that.

The workflow refuses a tag that disagrees with a manifest, that has no section in `CHANGELOG.md`, or that `main` does not have.
It leaves no release then.
Fix the cause, delete the tag here and on the remote, and tag again.

## What protects a release

The check of the tag stops a tag on the wrong commit.
It does not stop a person with write access who tags a commit with an edited workflow, as GitHub runs the workflow of the tagged commit.
Two settings of the repository cover that case:

- A tag ruleset on `v*` restricts who creates, moves or deletes the tags of releases.
- The jobs that may write or that receive a token run in the environment `release`.
  It has a required reviewer, and its deployment rule admits the tags `v*` only.
  An edited workflow gets those permissions only after a second person has approved the run.
