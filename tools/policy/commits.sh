#!/usr/bin/env bash
set -euo pipefail

base=${BASE:-}
git cat-file -e "$base^{commit}" 2>/dev/null || base=$(git rev-parse --verify --quiet HEAD~1 || true)
if [ "$(git rev-list --count --no-merges "$base..HEAD")" -eq 0 ]; then
  echo "No new commits but merges."
  exit 0
fi
cog check --ignore-merge-commits "$base..HEAD"
