#!/usr/bin/env bash
set -euo pipefail

base=${BASE:-}
git cat-file -e "$base^{commit}" 2>/dev/null || base=$(git rev-parse --verify --quiet HEAD~1 || true)
failed=0
for commit in $(git rev-list --reverse --no-merges "$base..HEAD"); do
  subject=$(git log -1 --format=%s "$commit")
  case $subject in 'Revert "'*) continue ;; esac
  report=$(cog check "$commit~1..$commit" 2>&1) || {
    printf '%s\n' "$report"
    failed=1
  }
done
exit "$failed"
