# shellcheck shell=bash
# The scripts beside this file source it. It makes the folder $1 and a folder of its own, $out
# and $work, installs Rust, and names the system that the compiler builds for in $TARGET.
# $SHARED_TOOLS is the folder of the shared scripts, for the commands of the caller.

SHARED_TOOLS=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
export SHARED_TOOLS
mkdir -p "$1"
out=$(cd "$1" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

digest() {
  if command -v sha256sum > /dev/null; then sha256sum "$@"; else shasum -a 256 "$@"; fi
}

# A path that programs outside of Git Bash read as well.
native() {
  if command -v cygpath > /dev/null; then cygpath -m "$1"; else printf '%s\n' "$1"; fi
}

# Pack a folder. The same files always give the same bytes.
pack() {
  local archive=${1##*/}.tar.gz
  "$(command -v gtar || command -v tar)" -C "${1%/*}" --sort=name --owner=0 --group=0 \
    --numeric-owner --mtime=@0 -czf "$out/$archive" "${1##*/}"
  (cd "$out" && digest "$archive" > "$archive.sha256")
  tar -tzf "$out/$archive"
}

if ! command -v rustup > /dev/null; then
  curl -fsSL https://sh.rustup.rs | sh -s -- -y --quiet --no-modify-path --profile minimal \
    --default-toolchain none
  PATH="${CARGO_HOME:-$HOME/.cargo}/bin:$PATH"
fi
if [ -z "${TOOLCHAIN:-}" ] && [ -f rust-toolchain.toml ]; then
  rustup toolchain install --no-self-update
else
  export RUSTUP_TOOLCHAIN=${TOOLCHAIN:-stable}
  rustup toolchain install "$RUSTUP_TOOLCHAIN" --profile minimal --no-self-update
fi
TARGET=$(rustc -vV | sed -n 's/^host: //p')
export TARGET
