#!/usr/bin/env bash
set -euo pipefail

read -ra checks <<< "${DENY_CHECKS:-advisories bans sources}"
status=0
while IFS= read -r lock; do
  dir=$(dirname "$lock")
  policy=$dir
  until [ -f "$policy/deny.toml" ] || [ "$policy" = . ]; do
    policy=$(dirname "$policy")
  done
  if [ ! -f "$policy/deny.toml" ]; then
    echo "::error file=$lock::There is no deny.toml beside or above this file."
    status=1
    continue
  fi
  echo "::group::$lock, by $policy/deny.toml"
  cargo deny --locked --manifest-path "$dir/Cargo.toml" --config "$policy/deny.toml" \
    check "${checks[@]}" || status=1
  echo "::endgroup::"
done < <(git ls-files -- Cargo.lock '*/Cargo.lock' | grep -Ev '(^|/)(fixtures|testdata)/' || true)
exit "$status"
