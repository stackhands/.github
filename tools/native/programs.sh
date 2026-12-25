#!/usr/bin/env bash
set -euo pipefail

# shellcheck source=tools/native/setup.sh
. "$(dirname "$0")/setup.sh"

PREFIX=$work/programs
CARGO_TARGET_DIR=$(native "$work/target")
export PREFIX CARGO_TARGET_DIR
read -ra packages <<< "$PROGRAMS"

eval "${BEFORE:-}"
mkdir "$PREFIX"
if [ -n "${BUILD:-}" ]; then
  eval "$BUILD"
else
  cargo build --release --locked "${packages[@]/#/--package=}" ${FEATURES:+--features "$FEATURES"}
  find "$CARGO_TARGET_DIR/release" -maxdepth 1 -type f \
    \( -name '*.exe' -o -perm -u+x ! -name '*.*' \) -exec cp {} "$PREFIX" \;
fi
shopt -s nullglob
cp README* CHANGELOG* LICENSE* "$PREFIX"
shopt -u nullglob
PATH=$PREFIX:$PATH
eval "${TEST:-}"

version=$(cargo pkgid --package "${packages[0]}")
folder=$work/$NAME-v${version##*[@#]}-$TARGET
mv "$PREFIX" "$folder"
pack "$folder"
