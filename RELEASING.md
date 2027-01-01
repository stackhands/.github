# Releasing

A release is a signed tag `vX.Y.Z` on `main`.
Use this guide for projects that call the shared workflows.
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
5. [Check the release rules](#what-protects-a-release) before you sign and push the tag.

   ```sh
   git tag -s -f vX.Y.Z -m "NAME X.Y.Z" 'vX.Y.Z^{}'
   git push origin vX.Y.Z
   ```

6. Check the tag, commit and workflow for the run.
   A job that uses `release` waits for approval when the environment has required reviewers.
   Send the run to a reviewer who can check the tagged commit and the workflow.
7. Check the release.
   It has the files, a bill of materials with the ending `.cdx.json`, and `SHA256SUMS`.
   This command checks where a file was built:

   ```sh
   gh attestation verify FILE --repo OWNER/NAME
   ```

8. If the release is a draft, publish it.
   Where the repository has immutable releases, nobody can change its files after that.

The tag check compares the version with each manifest and looks for its section in `CHANGELOG.md`.
It also checks that the default release branch contains the tagged commit.
If a check fails, correct the cause before a new release. Keep published tags intact.

## What protects a release

GitHub runs the workflow from the tagged commit.
Review the workflow with the code it releases.
Check the repository settings before the push, since an eligible tag can start a job immediately.

- In the [tag ruleset](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets#restrict-creations), check **Restrict creations**, **Restrict updates** and **Restrict deletions** separately.
  Check which roles can bypass each ruleset. A rule that protects published tags from edits can still allow a writer to create a new tag.
- The deployment rules for the `release` environment select which branches or tags can run jobs that use it.
  Restrict the release jobs to tags matching `v*`. This pattern checks the tag name.
- [Required reviewers](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments#required-reviewers) make a job wait for one of the listed people or teams to approve it.
  Choose a reviewer with access to the repository. For an independent review, turn on **Prevent self-review** and require administrators to follow the same review rules.

In **Settings**, open **Environments**, then **release**.
Check the tag patterns and the reviewers separately.
Check that each publishing job names this environment.
A release with only a tag pattern can proceed without a second person seeing the run.
