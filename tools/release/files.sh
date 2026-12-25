#!/usr/bin/env bash
set -euo pipefail

tag=$1
files=$2
sbom_folder=$3

name=${GITHUB_REPOSITORY##*/}
version=${tag#v}
mkdir -p "$files"
if [ -z "$(ls -A "$files")" ]; then
  git archive --format=tar.gz --prefix="$name-$version/" --output="$files/$name-$version.tar.gz" "$tag"
fi
sbom="$sbom_folder/$name-$version.cdx.json"
meerkat export-sbom --name "$name" --repo "$GITHUB_REPOSITORY" --version "$version" \
  --commit "$(git rev-parse "$tag^{commit}")" --out "$sbom"
echo "sbom=$sbom" >> "$GITHUB_OUTPUT"
