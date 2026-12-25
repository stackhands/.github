#!/usr/bin/env bash
# Installs the Cap'n Proto compiler `capnp` from the packages of the system: apt on Debian and
# Ubuntu, EPEL in a manylinux image, Homebrew on macOS. A build that compiles schemas calls it
# before cargo runs.
set -euo pipefail

if command -v capnp > /dev/null; then
  capnp --version
  exit 0
fi

as_root() {
  if [ "$(id -u)" = 0 ]; then "$@"; else sudo "$@"; fi
}

if command -v apt-get > /dev/null; then
  as_root apt-get update -qq
  as_root apt-get install -qq --no-install-recommends capnproto
elif command -v dnf > /dev/null; then
  as_root dnf install -y -q epel-release
  as_root dnf install -y -q capnproto
elif command -v brew > /dev/null; then
  HOMEBREW_NO_AUTO_UPDATE=1 brew install --quiet capnp
else
  echo "capnp.sh: this system has none of apt-get, dnf and brew" >&2
  exit 1
fi
capnp --version
