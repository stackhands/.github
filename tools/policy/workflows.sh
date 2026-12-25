#!/usr/bin/env bash
# Audit the workflows and actions of the repository in the current directory.
set -euo pipefail

rules=$(dirname "$(realpath "${BASH_SOURCE[0]}")")/zizmor.yml
options=(--config "$rules")
for own in .github/zizmor.yml .github/zizmor.yaml zizmor.yml zizmor.yaml; do
  [ -f "$own" ] && options=()
done
# Lines of the kind ::error:: only show in the summary of a run on GitHub.
[ "${GITHUB_ACTIONS:-}" = true ] && options+=(--format github)

status=0
zizmor --no-progress --no-online-audits --min-severity medium "${options[@]}" . || status=$?
# A repository without workflows has none to audit.
[ "$status" -eq 3 ] && status=0
exit "$status"
