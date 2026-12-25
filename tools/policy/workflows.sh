#!/usr/bin/env bash
set -euo pipefail

rules=$(dirname "$(realpath "${BASH_SOURCE[0]}")")/zizmor.yml
options=(--config "$rules")
for own in .github/zizmor.yml .github/zizmor.yaml zizmor.yml zizmor.yaml; do
  [ -f "$own" ] && options=()
done
[ "${GITHUB_ACTIONS:-}" = true ] && options+=(--format github)

nothing_to_audit=3
status=0
zizmor --no-progress --no-online-audits --min-severity medium "${options[@]}" . || status=$?
[ "$status" -eq "$nothing_to_audit" ] && status=0
exit "$status"
