#!/usr/bin/env bash
set -euo pipefail
shopt -s nullglob globstar

site=$(realpath "$2")
own=$(sed -n 's/.*<link rel="canonical" href="\([^"]*\/\).*/\1/p' "$site/index.html" | head -1)
pages=("$site"/**/*.html ./*.md skills/*/SKILL.md)
case $1 in
  inside)
    rustdoc_lines='\.rs\.html#[0-9]+(-[0-9]+)?$'
    lychee --no-progress --offline --include-fragments=anchor-only --root-dir "$site" \
      --index-files index.html --fallback-extensions html \
      ${own:+--remap "^${own//./\\.}(.*) file://$site/\$1"} \
      --exclude-path "$site/404.html" --exclude "$rustdoc_lines" "${pages[@]}"
    ;;
  outside)
    lychee --config "$(dirname "$0")/lychee.toml" --root-dir "$site" ${own:+--exclude "^${own//./\\.}"} \
      --exclude '^file:' "${pages[@]}"
    ;;
  *)
    echo "usage: links.sh inside|outside SITE" >&2
    exit 2
    ;;
esac
