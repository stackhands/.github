#!/usr/bin/env bash
# Install released static Linux binaries from the stackhands GitHub organization
# with SHA256SUMS verification.
#
# Usage:
#   install-stackhands.sh [--prefix DIR] [--tools "tool1 tool2" | all] [--arch x86_64|aarch64] [--dry-run]
set -euo pipefail

PREFIX="${HOME}/.local/bin"
ARCH="$(uname -m)"
TOOLS_ARG="all"
DRY_RUN=0

ALL_TOOLS=(
    eb-stack
    eb-local
    eb-pipeline
    eb-staged-rebuild
    eb-keep-logs
    eessi-arch-guard
    rfc9162
)

usage() {
    cat <<'EOF'
Usage: install-stackhands.sh [OPTIONS]

Install verified Linux static binaries for stackhands tools from GitHub Releases.

Options:
  --prefix DIR     Installation directory for binaries (default: ~/.local/bin)
  --tools LIST     Space- or comma-separated tool names, or "all" (default: all)
                   Supported: eb-stack eb-local eb-pipeline eb-staged-rebuild
                              eb-keep-logs eessi-arch-guard rfc9162
  --arch ARCH      Target architecture: x86_64 or aarch64 (default: uname -m)
  --dry-run        Print release API URLs and install plan without downloading
  -h, --help       Show this help text
EOF
}

while (( $# )); do
    case "$1" in
        --prefix)
            if (( $# < 2 )); then printf 'error: --prefix requires a directory\n' >&2; exit 2; fi
            PREFIX="$2"
            shift 2
            ;;
        --tools)
            if (( $# < 2 )); then printf 'error: --tools requires a value\n' >&2; exit 2; fi
            TOOLS_ARG="$2"
            shift 2
            ;;
        --arch)
            if (( $# < 2 )); then printf 'error: --arch requires x86_64 or aarch64\n' >&2; exit 2; fi
            ARCH="$2"
            shift 2
            ;;
        --dry-run)
            DRY_RUN=1
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            printf 'error: unknown option: %s\n' "$1" >&2
            usage >&2
            exit 2
            ;;
    esac
done

case "$ARCH" in
    x86_64|amd64) ARCH="x86_64" ;;
    aarch64|arm64) ARCH="aarch64" ;;
    *)
        printf 'error: unsupported architecture %s (supported: x86_64, aarch64)\n' "$ARCH" >&2
        exit 2
        ;;
esac

SELECTED=()
if [[ "$TOOLS_ARG" == "all" ]]; then
    SELECTED=("${ALL_TOOLS[@]}")
else
    IFS=', ' read -r -a RAW_TOOLS <<< "$TOOLS_ARG"
    for item in "${RAW_TOOLS[@]}"; do
        [[ -z "$item" ]] && continue
        valid=0
        for known in "${ALL_TOOLS[@]}"; do
            if [[ "$item" == "$known" ]]; then
                valid=1
                break
            fi
        done
        if (( ! valid )); then
            printf 'error: unknown tool %s (supported: %s)\n' "$item" "${ALL_TOOLS[*]}" >&2
            exit 2
        fi
        SELECTED+=("$item")
    done
fi

if (( ${#SELECTED[@]} == 0 )); then
    printf 'error: no tools selected\n' >&2
    exit 2
fi

binary_name_for() {
    case "$1" in
        rfc9162) printf '%s' "rfc9162-sidecar" ;;
        *) printf '%s' "$1" ;;
    esac
}

if (( DRY_RUN )); then
    printf 'stackhands dry-run plan (arch=%s, prefix=%s):\n' "$ARCH" "$PREFIX"
    for tool in "${SELECTED[@]}"; do
        bin="$(binary_name_for "$tool")"
        printf '  - %s -> %s/%s (latest release: https://api.github.com/repos/stackhands/%s/releases/latest)\n' \
            "$tool" "$PREFIX" "$bin" "$tool"
    done
    exit 0
fi

for cmd in curl sha256sum tar install python3; do
    if ! command -v "$cmd" >/dev/null 2>&1; then
        printf 'error: required command not found: %s\n' "$cmd" >&2
        exit 1
    fi
done

mkdir -p "$PREFIX"
WORKDIR="$(mktemp -d)"
trap 'rm -rf "$WORKDIR"' EXIT

install_tool() {
    local tool="$1"
    local bin
    bin="$(binary_name_for "$tool")"
    local api="https://api.github.com/repos/stackhands/${tool}/releases/latest"
    local meta="$WORKDIR/${tool}.release.json"

    printf '==> %s (arch=%s)\n' "$tool" "$ARCH"
    curl --proto '=https' --tlsv1.2 -fsSL \
        -H 'Accept: application/vnd.github+json' \
        "$api" -o "$meta"

    local asset_info
    asset_info="$(python3 - "$meta" "$ARCH" "$bin" <<'PY'
import json, sys

meta_path, arch, bin_name = sys.argv[1:4]
with open(meta_path, encoding="utf-8") as fh:
    rel = json.load(fh)

assets = rel.get("assets", [])
sums_url = ""
sums_name = ""
asset_url = ""
asset_name = ""

for a in assets:
    name = a.get("name", "")
    url = a.get("browser_download_url", "")
    if name in ("SHA256SUMS", "sha256sums.txt") or name.endswith(".sha256"):
        if name == "SHA256SUMS" or not sums_url:
            sums_url, sums_name = url, name

# Prefer linux-musl static binary or tarball matching arch.
candidates = []
for a in assets:
    name = a.get("name", "")
    url = a.get("browser_download_url", "")
    if arch not in name or "linux" not in name:
        continue
    if name.endswith((".sig", ".pem", ".json", ".sha256", ".asc", ".whl", ".sbom")):
        continue
    score = 0
    if "musl" in name:
        score += 10
    if name.endswith((".tar.xz", ".tar.gz")):
        score += 5
    elif bin_name in name:
        score += 4
    candidates.append((score, name, url))

candidates.sort(reverse=True)
if candidates:
    _, asset_name, asset_url = candidates[0]

if not asset_url:
    raise SystemExit(f"no Linux {arch} release asset found in {rel.get('tag_name', 'latest')}")
if not sums_url:
    raise SystemExit(f"no SHA256SUMS asset found in {rel.get('tag_name', 'latest')}")

print(f"{asset_name}\t{asset_url}\t{sums_name}\t{sums_url}")
PY
    )"

    local asset_name asset_url sums_name sums_url
    IFS=$'\t' read -r asset_name asset_url sums_name sums_url <<< "$asset_info"

    local tdir="$WORKDIR/$tool"
    mkdir -p "$tdir"
    curl --proto '=https' --tlsv1.2 -fsSL "$asset_url" -o "$tdir/$asset_name"
    curl --proto '=https' --tlsv1.2 -fsSL "$sums_url" -o "$tdir/$sums_name"

    (
        cd "$tdir"
        if ! grep -F -- "$asset_name" "$sums_name" | sha256sum --check -; then
            printf 'error: SHA-256 verification failed for %s\n' "$asset_name" >&2
            exit 1
        fi
    )

    local bin_path=""
    case "$asset_name" in
        *.tar.xz)
            tar -xJf "$tdir/$asset_name" -C "$tdir"
            bin_path="$(find "$tdir" -type f -name "$bin" | head -n 1)"
            ;;
        *.tar.gz)
            tar -xzf "$tdir/$asset_name" -C "$tdir"
            bin_path="$(find "$tdir" -type f -name "$bin" | head -n 1)"
            ;;
        *)
            bin_path="$tdir/$asset_name"
            ;;
    esac

    if [[ -z "$bin_path" || ! -f "$bin_path" ]]; then
        printf 'error: binary %s not found inside %s\n' "$bin" "$asset_name" >&2
        exit 1
    fi

    install -m 0755 "$bin_path" "$PREFIX/$bin"
    printf '    installed %s -> %s/%s\n' "$asset_name" "$PREFIX" "$bin"
}

for tool in "${SELECTED[@]}"; do
    install_tool "$tool"
done

printf 'Done. Ensure %s is on PATH.\n' "$PREFIX"
