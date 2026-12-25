#!/usr/bin/env bash
# Check that the new commits of the repository in the current directory follow Conventional
# Commits, by its cog.toml.
#
#   BASE  the commit before the new ones; without it, or after a forced push, only the last
#         commit is new
set -euo pipefail

base=${BASE:-}
git cat-file -e "$base^{commit}" 2>/dev/null || base=$(git rev-parse --verify --quiet HEAD~1 || true)
if [ "$(git rev-list --count --no-merges "$base..HEAD")" -eq 0 ]; then
  echo "No new commits but merges."
  exit 0
fi
cog check --ignore-merge-commits "$base..HEAD"
