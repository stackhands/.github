#!/usr/bin/env bash
# Gather the files of a release and write its bill of materials.
#
#   files.sh TAG FILES OUT
#
# FILES is the folder with the files that were built. Without one it gets an archive of the
# sources. The bill of materials goes to the folder OUT, and its path to GITHUB_OUTPUT.
set -euo pipefail

name=${GITHUB_REPOSITORY##*/}
version=${1#v}
mkdir -p "$2"
if [ -z "$(ls -A "$2")" ]; then
  git archive --format=tar.gz --prefix="$name-$version/" --output="$2/$name-$version.tar.gz" "$1"
fi
sbom="$3/$name-$version.cdx.json"
meerkat export-sbom --name "$name" --repo "$GITHUB_REPOSITORY" --version "$version" \
  --commit "$(git rev-parse "$1^{commit}")" --out "$sbom"
echo "sbom=$sbom" >> "$GITHUB_OUTPUT"
