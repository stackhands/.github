#!/usr/bin/env bash
set -euo pipefail

site=$(realpath "$2")
case $1 in
  inside)
    rustdoc_lines='\.rs\.html#[0-9]+(-[0-9]+)?$'
    lychee --no-progress --offline --include-fragments=anchor-only --root-dir "$site" \
      --index-files index.html --exclude-path "$site/404.html" --exclude "$rustdoc_lines" \
      "$site/**/*.html"
    ;;
  outside)
    own=$(sed -n 's/.*<link rel="canonical" href="\([^"]*\/\).*/\1/p' "$site/index.html" | head -1)
    lychee --config "$(dirname "$0")/lychee.toml" ${own:+--exclude "^${own//./\\.}"} \
      --exclude '^file:' "$site/**/*.html"
    ;;
  *)
    echo "usage: links.sh inside|outside SITE" >&2
    exit 2
    ;;
esac
