#!/usr/bin/env bash
# Check the links of a built manual.
#
#   links.sh inside SITE    each link within the manual leads to a page and a place in it
#   links.sh outside SITE   each other site that the manual names answers
set -euo pipefail

site=$(realpath "$2")
case $1 in
  inside)
    # A link to a folder means its index page, and 404.html is shown at any address.
    lychee --no-progress --offline --include-fragments=anchor-only --root-dir "$site" \
      --index-files index.html --exclude-path "$site/404.html" "$site/**/*.html"
    ;;
  outside)
    # At its own address the manual is the version before this one.
    own=$(sed -n 's/.*<link rel="canonical" href="\([^"]*\/\).*/\1/p' "$site/index.html" | head -1)
    lychee --config "$(dirname "$0")/lychee.toml" ${own:+--exclude "^${own//./\\.}"} \
      --exclude '^file:' "$site/**/*.html"
    ;;
  *)
    echo "usage: links.sh inside|outside SITE" >&2
    exit 2
    ;;
esac
