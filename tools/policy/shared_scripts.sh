#!/usr/bin/env bash
set -euo pipefail

tools_dir=$(dirname "$(dirname "$(realpath "${BASH_SOURCE[0]}")")")
prefix='# Source of truth: stackhands/.github/tools/'
pattern='^# Source of truth: stackhands/\.github/tools/[^[:space:]]+$'
status=0

while IFS= read -r file; do
  [ -f "$file" ] || continue
  head5=$(head -n 5 "$file")
  line=$(grep -m1 -E "$pattern" <<< "$head5" || true)
  [ -n "$line" ] || continue
  rel=${line#"$prefix"}
  case $rel in
    ''|/*|*..*)
      echo "::error file=$file::Invalid shared script reference: $rel"
      status=1
      continue
      ;;
  esac
  canonical="$tools_dir/$rel"
  if [ ! -f "$canonical" ]; then
    echo "::error file=$file::Unknown shared script: stackhands/.github/tools/$rel"
    status=1
    continue
  fi
  if ! cmp -s "$file" "$canonical"; then
    echo "::error file=$file::This copy differs from stackhands/.github/tools/$rel."
    diff -u "$canonical" "$file" || true
    status=1
  fi
done < <(git grep -Il -F "$prefix" || true)

exit "$status"
