#!/usr/bin/env bash
set -euo pipefail

# shellcheck source=tools/native/setup.sh
. "$(dirname "$0")/setup.sh"

PREFIX=$(native "$work/library")
export PREFIX

version=0.10.28
prebuilt() {
  curl -fsSL --retry 5 --output "$work/$1" \
    "https://github.com/lu-zero/cargo-c/releases/download/v$version/$1"
  digest -c - <<< "$2  $work/$1"
  mkdir -p "$work/cargo-c/bin"
  case $1 in
    *.tar.gz) tar -xzf "$work/$1" -C "$work/cargo-c/bin" ;;
    *windows*) /c/Windows/System32/tar.exe -xf "$work/$1" -C "$work/cargo-c/bin" ;;
    *) unzip -q "$work/$1" -d "$work/cargo-c/bin" ;;
  esac
}
case $TARGET in
  x86_64-*-linux-*)
    prebuilt cargo-c-x86_64-unknown-linux-musl.tar.gz \
      debde8114216946e3f48cd8ec0c92e79734ec728baacd73e99d2889b56f18b3b
    ;;
  aarch64-*-linux-*)
    prebuilt cargo-c-aarch64-unknown-linux-musl.tar.gz \
      8a04c74e5e430a8d508142cdbe6174583b9f268f16904484484d75bbffcb01c0
    ;;
  aarch64-apple-*)
    prebuilt cargo-c-macos.zip 6fe6bafcf55d357eed1afa7c2114a793d264993898f60d46e4bef4558b2b2ed4
    ;;
  x86_64-*-windows-msvc)
    prebuilt cargo-c-windows-msvc.zip \
      f06f3236d0cf8f8e526fbd0b2d57824890cf8a2e2da8bf01d069d06eb6132546
    ;;
  *)
    rustup toolchain install stable --profile minimal --no-self-update
    cargo +stable install --quiet --locked --root "$work/cargo-c" --version "$version" cargo-c
    ;;
esac
PATH="$work/cargo-c/bin:$PATH"

eval "${BEFORE:-}"
if [ -n "${BUILD:-}" ]; then
  eval "$BUILD"
else
  cargo cinstall --release --locked --package "$LIBRARY" ${FEATURES:+--features "$FEATURES"} \
    --prefix="$PREFIX" --libdir=lib
fi

# The library works from any folder: pkg-config finds the other files from its own file, and
# a program on macOS looks up the library by its search path.
export PKG_CONFIG_PATH=$PREFIX/lib/pkgconfig
file=$(ls "$PKG_CONFIG_PATH"/*.pc)
perl -pi -e 's|^prefix=.*|prefix=\${pcfiledir}/../..|' "$file"
for shared in "$PREFIX"/lib/*.dylib; do
  if [ -f "$shared" ] && [ ! -L "$shared" ]; then
    install_name_tool -id "@rpath/$(basename "$(otool -D "$shared" | tail -1)")" "$shared"
    codesign --force --sign - "$shared"
  fi
done
rm -f "$PREFIX"/bin/*.pdb
cp LICENSE* "$PREFIX"
eval "${TEST:-}"

folder=$work/$(basename "$file" .pc)-clib-$(sed -n 's/^Version: *//p' "$file")-$TARGET
mv "$PREFIX" "$folder"
pack "$folder"
