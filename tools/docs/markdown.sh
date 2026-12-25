#!/usr/bin/env bash
set -euo pipefail

out=$1
filter=$(dirname "$0")/markdown.lua
leave_out=(':!:*newsfragments/*' ':!:changelog.d/*' ':!:third_party/*' ':!:subprojects/*')

while IFS= read -r -d '' page; do
  text=$out/${page%.org}.md
  mkdir -p "$(dirname "$text")"
  timeout 60 pandoc --from org --to gfm --wrap none --lua-filter "$filter" \
    --output "$text" "$page" || { echo "pandoc cannot read $page" >&2; exit 1; }
  if ! grep -q '[^[:space:]]' "$text"; then
    echo "$page has no text of its own"
    rm "$text"
  fi
done < <(git ls-files -z -- '*.org' "${leave_out[@]}")
while IFS= read -r -d '' page; do
  if [ ! -e "$out/$page" ]; then
    mkdir -p "$(dirname "$out/$page")"
    cp "$page" "$out/$page"
  fi
done < <(git ls-files -z -- '*.md' '*.rst' "${leave_out[@]}")
