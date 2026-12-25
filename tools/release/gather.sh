#!/usr/bin/env bash
set -euo pipefail

tag=$1
parts=$2
files=$3

base=${GITHUB_REPOSITORY##*/}-${tag#v}
mkdir -p "$parts" "$files"
while IFS= read -r -d '' part; do
  name=${part#"$parts"/*/}
  if [ -e "$files/$name" ] && ! cmp -s "$part" "$files/$name"; then
    echo "::error::Two artifacts have different files with the name $name."
    exit 1
  fi
  mkdir -p "$(dirname "$files/$name")"
  cp "$part" "$files/$name"
done < <(find "$parts" -mindepth 2 -type f -print0)
while IFS= read -r -d '' folder; do
  tar -C "$files" --sort=name --owner=0 --group=0 --numeric-owner --mtime=@0 \
    -czf "$files/$base-${folder##*/}.tar.gz" "${folder##*/}"
  rm -r "$folder"
done < <(find "$files" -mindepth 1 -maxdepth 1 -type d -print0)
if [ -z "$(ls -A "$files")" ]; then
  git archive --format=tar.gz --prefix="$base/" --output="$files/$base.tar.gz" "$tag"
fi
ls -l "$files"
