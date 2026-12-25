#!/usr/bin/env bash
set -euo pipefail

while read -r repository branch; do
  [ -n "$repository" ] || continue
  git clone --quiet --depth 1 --branch "$branch" \
    "https://github.com/$repository" "$1/${repository##*/}"
done <<< "$BESIDE"
