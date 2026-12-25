#!/usr/bin/env bash
set -euo pipefail

declare -A runners=(
  [linux-x86_64]="ubuntu-latest x86_64" [linux-aarch64]="ubuntu-24.04-arm aarch64"
  [macos-arm64]="macos-15 arm64" [macos-x86_64]="macos-15-intel x86_64"
  [windows-x86_64]="windows-2022 AMD64"
)
for system in $1; do
  read -r os arch <<< "${runners[$system]:?is not a system of this workflow}"
  jq -nc '$ARGS.named' --arg system "$system" --arg os "$os" --arg arch "$arch"
done | jq -sc . | sed 's/^/matrix=/'
