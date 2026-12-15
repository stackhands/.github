#!/usr/bin/env bash
# Install released static Linux binaries from the stackhands GitHub organization
# with SHA256SUMS verification.
#
# Usage:
#   install-stackhands.sh [--prefix DIR] [--tools "tool1 tool2" | all] [--arch x86_64|aarch64]
#                         [--version TOOL=TAG] [--sha256 TOOL=HEX] [--require-attestation] [--dry-run]
#
# Three checks, from weakest to strongest:
#
# 1. The asset matches the checksum file of its own release. This catches a
#    damaged download; whoever can replace the asset can replace the file.
# 2. --version TOOL=TAG with --sha256 TOOL=HEX (or STACKHANDS_<TOOL>_VERSION
#    and STACKHANDS_<TOOL>_SHA256, the tool name in upper case with "_" for
#    "-") pins the release and the SHA-256 of the asset for this
#    architecture. A different asset is refused, whatever the release says.
# 3. With gh on PATH, `gh attestation verify` checks the build provenance of
#    the asset against the tool's repository, and a failed check installs
#    nothing. Without gh the script warns and goes on, unless
#    --require-attestation makes that fatal.
#
# An unattended install, such as one a service account runs, passes
# --version, --sha256 and --require-attestation.
set -euo pipefail

PREFIX="${HOME}/.local/bin"
ARCH="$(uname -m)"
TOOLS_ARG="all"
DRY_RUN=0
REQUIRE_ATTESTATION=0
declare -A PIN_VERSION=()
declare -A PIN_SHA256=()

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
  --version TOOL=TAG
                   Install release TAG of TOOL instead of the latest release.
                   Repeat for more tools. Environment: STACKHANDS_<TOOL>_VERSION
                   (STACKHANDS_EB_LOCAL_VERSION for eb-local).
  --sha256 TOOL=HEX
                   Refuse TOOL unless the downloaded asset has this SHA-256.
                   Needs a version for the same tool. Repeat for more tools.
                   Environment: STACKHANDS_<TOOL>_SHA256.
  --require-attestation
                   Fail when gh is not on PATH, instead of warning that build
                   provenance was not verified. With gh present a failed
                   `gh attestation verify` always fails the install.
  --dry-run        Print release API URLs and install plan without downloading
  -h, --help       Show this help text
EOF
}

# split_pin OPTION VALUE: check VALUE is TOOL=SOMETHING and print "TOOL SOMETHING".
split_pin() {
    case "$2" in
        ?*=?*) printf '%s %s' "${2%%=*}" "${2#*=}" ;;
        *)
            printf 'error: %s requires TOOL=VALUE, got %s\n' "$1" "$2" >&2
            exit 2
            ;;
    esac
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
        --version)
            if (( $# < 2 )); then printf 'error: --version requires TOOL=TAG\n' >&2; exit 2; fi
            pin="$(split_pin --version "$2")"
            PIN_VERSION["${pin%% *}"]="${pin#* }"
            shift 2
            ;;
        --sha256)
            if (( $# < 2 )); then printf 'error: --sha256 requires TOOL=HEX\n' >&2; exit 2; fi
            pin="$(split_pin --sha256 "$2")"
            PIN_SHA256["${pin%% *}"]="${pin#* }"
            shift 2
            ;;
        --require-attestation)
            REQUIRE_ATTESTATION=1
            shift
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

# A pin names a supported tool; a typo must not pass as "no pin".
for pinned in "${!PIN_VERSION[@]}" "${!PIN_SHA256[@]}"; do
    valid=0
    for known in "${ALL_TOOLS[@]}"; do
        if [[ "$pinned" == "$known" ]]; then valid=1; break; fi
    done
    if (( ! valid )); then
        printf 'error: pin names unknown tool %s (supported: %s)\n' "$pinned" "${ALL_TOOLS[*]}" >&2
        exit 2
    fi
done

# Arguments win over the environment. STACKHANDS_EB_LOCAL_VERSION and
# STACKHANDS_EB_LOCAL_SHA256 pin eb-local.
for tool in "${SELECTED[@]}"; do
    env_stem="${tool^^}"
    env_stem="STACKHANDS_${env_stem//-/_}"
    env_version="${env_stem}_VERSION"
    env_sha256="${env_stem}_SHA256"
    if [[ -z "${PIN_VERSION[$tool]:-}" && -n "${!env_version:-}" ]]; then
        PIN_VERSION["$tool"]="${!env_version}"
    fi
    if [[ -z "${PIN_SHA256[$tool]:-}" && -n "${!env_sha256:-}" ]]; then
        PIN_SHA256["$tool"]="${!env_sha256}"
    fi
    if [[ -n "${PIN_VERSION[$tool]:-}" && ! "${PIN_VERSION[$tool]}" =~ ^[A-Za-z0-9._+-]+$ ]]; then
        printf 'error: version %s for %s is not a release tag\n' "${PIN_VERSION[$tool]}" "$tool" >&2
        exit 2
    fi
    if [[ -n "${PIN_SHA256[$tool]:-}" ]]; then
        PIN_SHA256["$tool"]="${PIN_SHA256[$tool],,}"
        if [[ ! "${PIN_SHA256[$tool]}" =~ ^[0-9a-f]{64}$ ]]; then
            printf 'error: sha256 for %s is not 64 hexadecimal digits\n' "$tool" >&2
            exit 2
        fi
        # A digest of "whatever is latest" breaks at the next release and
        # says nothing about which release was reviewed.
        if [[ -z "${PIN_VERSION[$tool]:-}" ]]; then
            printf 'error: a sha256 for %s needs a version for %s as well\n' "$tool" "$tool" >&2
            exit 2
        fi
    fi
done

release_api_for() {
    if [[ -n "${PIN_VERSION[$1]:-}" ]]; then
        printf 'https://api.github.com/repos/stackhands/%s/releases/tags/%s' "$1" "${PIN_VERSION[$1]}"
    else
        printf 'https://api.github.com/repos/stackhands/%s/releases/latest' "$1"
    fi
}

if (( DRY_RUN )); then
    printf 'stackhands dry-run plan (arch=%s, prefix=%s):\n' "$ARCH" "$PREFIX"
    for tool in "${SELECTED[@]}"; do
        bin="$(binary_name_for "$tool")"
        if [[ -n "${PIN_VERSION[$tool]:-}" ]]; then
            printf '  - %s -> %s/%s (release %s: %s, sha256 %s)\n' \
                "$tool" "$PREFIX" "$bin" "${PIN_VERSION[$tool]}" "$(release_api_for "$tool")" \
                "${PIN_SHA256[$tool]:-not pinned}"
        else
            printf '  - %s -> %s/%s (latest release: %s)\n' \
                "$tool" "$PREFIX" "$bin" "$(release_api_for "$tool")"
        fi
    done
    exit 0
fi

for cmd in curl sha256sum tar install python3; do
    if ! command -v "$cmd" >/dev/null 2>&1; then
        printf 'error: required command not found: %s\n' "$cmd" >&2
        exit 1
    fi
done

HAVE_GH=0
if command -v gh >/dev/null 2>&1; then
    HAVE_GH=1
elif (( REQUIRE_ATTESTATION )); then
    printf 'error: --require-attestation needs gh on PATH to verify build provenance\n' >&2
    exit 1
fi

mkdir -p "$PREFIX"
WORKDIR="$(mktemp -d)"
trap 'rm -rf "$WORKDIR"' EXIT

install_tool() {
    local tool="$1"
    local bin
    bin="$(binary_name_for "$tool")"
    local api
    api="$(release_api_for "$tool")"
    local meta="$WORKDIR/${tool}.release.json"

    printf '==> %s (arch=%s)\n' "$tool" "$ARCH"
    curl --proto '=https' --tlsv1.2 -fsSL \
        -H 'Accept: application/vnd.github+json' \
        "$api" -o "$meta"

    local asset_info
    if ! asset_info="$(python3 - "$meta" "$ARCH" "$bin" "$TOOLS_ARG" <<'PY'
import json, sys

meta_path, arch, bin_name, tools_arg = sys.argv[1:5]
with open(meta_path, encoding="utf-8") as fh:
    rel = json.load(fh)

assets = rel.get("assets", [])
tag = rel.get("tag_name", "latest")

# Prefer linux-musl static binary or tarball matching arch.
candidates = []
for a in assets:
    name = a.get("name", "")
    url = a.get("browser_download_url", "")
    if arch not in name or "linux" not in name:
        continue
    if name.endswith((".sig", ".pem", ".json", ".sha256", ".asc", ".whl", ".sbom", ".sum")):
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
if not candidates:
    if tools_arg == "all" and not assets:
        print(f"SKIP\t{tag}\tno binary release assets published")
        raise SystemExit(0)
    raise SystemExit(f"no Linux {arch} release asset found in {tag}")

_, asset_name, asset_url = candidates[0]

# Match the checksum file for the chosen asset: prefer an exact per-asset
# `<asset>.sha256` sidecar, then a consolidated checksum manifest.
sums_by_name = {
    a.get("name", ""): a.get("browser_download_url", "")
    for a in assets
    if a.get("name") and a.get("browser_download_url")
}
sums_name = ""
sums_url = ""
for preferred in (f"{asset_name}.sha256", "SHA256SUMS", "sha256.sum", "sha256sums.txt"):
    if preferred in sums_by_name:
        sums_name = preferred
        sums_url = sums_by_name[preferred]
        break

if not sums_url:
    raise SystemExit(f"no checksum asset found for {asset_name} in {tag}")

print(f"OK\t{asset_name}\t{asset_url}\t{sums_name}\t{sums_url}")
PY
    )"; then
        return 1
    fi

    local status asset_name asset_url sums_name sums_url
    IFS=$'\t' read -r status asset_name asset_url sums_name sums_url <<< "$asset_info"
    if [[ "$status" == "SKIP" ]]; then
        printf '    skipped %s (%s: %s)\n' "$tool" "$asset_name" "$asset_url" >&2
        return 0
    fi

    local tdir="$WORKDIR/$tool"
    mkdir -p "$tdir"
    curl --proto '=https' --tlsv1.2 -fsSL "$asset_url" -o "$tdir/$asset_name"
    curl --proto '=https' --tlsv1.2 -fsSL "$sums_url" -o "$tdir/$sums_name"

    (
        cd "$tdir"
        expected_hash="$(python3 - "$sums_name" "$asset_name" <<'PY'
import re, sys

sums_path, asset_name = sys.argv[1:3]
with open(sums_path, encoding="utf-8") as fh:
    lines = [line.strip() for line in fh if line.strip()]

hex_re = re.compile(r"^[0-9a-fA-F]{64}$")
# Single-line bare digest file (e.g. `<asset>.sha256` with hash only).
if len(lines) == 1 and hex_re.match(lines[0]):
    print(lines[0].lower())
    raise SystemExit(0)

for line in lines:
    parts = line.split(None, 1)
    if len(parts) != 2 or not hex_re.match(parts[0]):
        continue
    fname = parts[1].lstrip("*").lstrip("./")
    if fname == asset_name or fname.endswith("/" + asset_name):
        print(parts[0].lower())
        raise SystemExit(0)

raise SystemExit(f"no checksum entry for {asset_name} in {sums_path}")
PY
        )"
        if ! printf '%s  %s\n' "$expected_hash" "$asset_name" | sha256sum --check -; then
            printf 'error: SHA-256 verification failed for %s\n' "$asset_name" >&2
            exit 1
        fi
    )

    # The pinned digest comes from the caller, not from the release, so it
    # holds when the release and its checksum file are replaced together.
    local want="${PIN_SHA256[$tool]:-}"
    if [[ -n "$want" ]]; then
        local got
        got="$(sha256sum "$tdir/$asset_name" | cut -d ' ' -f 1)"
        if [[ "$got" != "$want" ]]; then
            printf 'error: %s has sha256 %s, expected %s; nothing was installed\n' \
                "$asset_name" "$got" "$want" >&2
            exit 1
        fi
        printf '    sha256 matches the pinned value\n'
    fi

    # Build provenance: the asset was built by a workflow of the tool's
    # repository. A failed check installs nothing.
    if (( HAVE_GH )); then
        if ! gh attestation verify "$tdir/$asset_name" --repo "stackhands/${tool}"; then
            printf 'error: build provenance verification failed for %s; nothing was installed\n' \
                "$asset_name" >&2
            exit 1
        fi
    else
        printf 'warning: gh not found; build provenance of %s was NOT verified\n' "$asset_name" >&2
    fi

    local installed=0
    case "$asset_name" in
        *.tar.xz|*.tar.gz)
            local xdir="$tdir/extract"
            mkdir -p "$xdir"
            if [[ "$asset_name" == *.tar.xz ]]; then
                tar -xJf "$tdir/$asset_name" -C "$xdir"
            else
                tar -xzf "$tdir/$asset_name" -C "$xdir"
            fi
            # Install the primary binary plus any sibling executables in the archive
            # (e.g. eb-pipeline ships eb-pipeline alongside eb-cvmfs, eb-junit, etc.).
            while IFS= read -r -d '' exe; do
                local exe_name
                exe_name="$(basename "$exe")"
                install -m 0755 "$exe" "$PREFIX/$exe_name"
                printf '    installed %s -> %s/%s\n' "$exe_name" "$PREFIX" "$exe_name"
                installed=$((installed + 1))
            done < <(find "$xdir" -type f -perm -0100 -print0)
            if (( installed == 0 )); then
                local fallback
                fallback="$(find "$xdir" -type f -name "$bin" | head -n 1)"
                if [[ -n "$fallback" && -f "$fallback" ]]; then
                    install -m 0755 "$fallback" "$PREFIX/$bin"
                    printf '    installed %s -> %s/%s\n' "$asset_name" "$PREFIX" "$bin"
                    installed=1
                fi
            fi
            ;;
        *)
            install -m 0755 "$tdir/$asset_name" "$PREFIX/$bin"
            printf '    installed %s -> %s/%s\n' "$asset_name" "$PREFIX" "$bin"
            installed=1
            ;;
    esac

    if (( installed == 0 )); then
        printf 'error: binary %s not found inside %s\n' "$bin" "$asset_name" >&2
        exit 1
    fi
}

for tool in "${SELECTED[@]}"; do
    install_tool "$tool"
done

printf 'Done. Ensure %s is on PATH.\n' "$PREFIX"
