#!/usr/bin/env bash
# Install released static Linux binaries from the stackhands GitHub organization
# with SHA-256 verification and GitHub build provenance for that release tag.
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
# 3. `gh attestation verify` checks that stackhands/<tool>'s release workflow
#    signed this asset for refs/tags/<tag>. The release tag must be the pin
#    when one was requested. Without gh the install stops, unless a digest
#    pin is set; --require-attestation makes a missing gh fatal either way.
#
# One release asset is selected. Its name is the tool, the architecture, and
# musl, as a .tar.xz, a .tar.gz, or the bare binary. Anything else is ignored.
# Two matches stop the install. The archive may only contain that tool's own
# binaries; curl, sha256sum, tar, python3, gh, and install are bound to the
# paths resolved before anything is copied onto PATH.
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
                   Fail when gh is not on PATH, instead of allowing a digest
                   pin to stand in for build provenance. With gh present a
                   failed `gh attestation verify` always fails the install.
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

# Basenames this tool is allowed to place on PATH. Anything else that is
# executable inside the archive is refused, including names that already
# exist as system tools.
allowed_basenames() {
    case "$1" in
        eb-pipeline)
            printf '%s' "eb-pipeline,eb-cvmfs,eb-junit,eb-admin-report,eb-shard-weights,eb-retry-list,eb-test-map,eb-pipeline-guest-init"
            ;;
        *)
            binary_name_for "$1"
            ;;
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

PREFIX="${PREFIX%/}"
SAFE_PATH=""
IFS=':' read -r -a PATH_ENTRIES <<< "${PATH}"
for entry in "${PATH_ENTRIES[@]}"; do
    [[ -z "$entry" || "$entry" == "$PREFIX" ]] && continue
    SAFE_PATH="${SAFE_PATH:+$SAFE_PATH:}$entry"
done

require_bin() {
    local name="$1" path
    path="$(PATH="$SAFE_PATH" command -v "$name" 2>/dev/null || true)"
    if [[ "$path" != /* || ! -x "$path" || -d "$path" ]]; then
        printf 'error: required command not found: %s\n' "$name" >&2
        exit 1
    fi
    printf '%s\n' "$path"
}

CURL="$(require_bin curl)"
SHA256SUM="$(require_bin sha256sum)"
TAR="$(require_bin tar)"
PYTHON3="$(require_bin python3)"
INSTALL_BIN="$(require_bin install)"
if [[ ! -x "$TAR" ]]; then
    printf 'error: tar is not executable: %s\n' "$TAR" >&2
    exit 1
fi
GH="$(PATH="$SAFE_PATH" command -v gh 2>/dev/null || true)"
if [[ "$GH" != /* || ! -x "$GH" || -d "$GH" ]]; then
    GH=""
fi
readonly CURL SHA256SUM TAR PYTHON3 INSTALL_BIN GH

if [[ -z "$GH" ]] && (( REQUIRE_ATTESTATION )); then
    printf 'error: --require-attestation needs gh on PATH to verify build provenance\n' >&2
    exit 1
fi

mkdir -p "$PREFIX"
umask 077
WORKDIR="$(mktemp -d)"
trap 'rm -rf "$WORKDIR"' EXIT

install_tool() {
    local tool="$1"
    local bin allow pin
    bin="$(binary_name_for "$tool")"
    allow="$(allowed_basenames "$tool")"
    pin="${PIN_VERSION[$tool]:-}"
    local api
    api="$(release_api_for "$tool")"
    local meta="$WORKDIR/${tool}.release.json"
    local select_err="$WORKDIR/${tool}.select.err"

    printf '==> %s (arch=%s)\n' "$tool" "$ARCH"
    local api_eff
    api_eff="$("$CURL" --proto '=https' --proto-redir '=https' --tlsv1.2 --max-redirs 5 -fsSL \
        -H 'Accept: application/vnd.github+json' \
        -o "$meta" -w '%{url_effective}' "$api")"
    "$PYTHON3" - "$api" "$api_eff" "${STACKHANDS_INSTALL_TEST_LOOPBACK:-0}" <<'PY'
import re, sys
from urllib.parse import urlsplit

test_loopback = sys.argv[3] == "1"
allowed = {
    "github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
    "api.github.com",
}
loopback = {"127.0.0.1", "localhost", "::1"}

def check(url):
    if not url or re.search(r"[\x00-\x20]", url):
        raise SystemExit(f"refusing download url {url!r}")
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if parts.username or parts.password or parts.fragment:
        raise SystemExit(f"refusing download url {url!r}")
    if test_loopback and host in loopback and parts.scheme in {"http", "https"}:
        return
    if parts.scheme != "https" or host not in allowed:
        raise SystemExit(f"refusing download url host {host or url!r}")

for url in sys.argv[1:3]:
    check(url)
PY

    local asset_info rc
    set +e
    asset_info="$("$PYTHON3" - "$meta" "$ARCH" "$bin" "$TOOLS_ARG" "$pin" "${STACKHANDS_INSTALL_TEST_LOOPBACK:-0}" 2>"$select_err" <<'PY'
import json, re, sys
from urllib.parse import urlsplit

meta_path, arch, bin_name, tools_arg, pin, test_loopback = sys.argv[1:7]
test_loopback = test_loopback == "1"

def fail(code, msg):
    print(msg, file=sys.stderr)
    raise SystemExit(code)

SAFE_NAME = re.compile(r"^[A-Za-z0-9._+-]+$")
ALLOWED_HOSTS = {
    "github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
    "api.github.com",
}
LOOPBACK = {"127.0.0.1", "localhost", "::1"}

def check_name(name):
    if not isinstance(name, str) or not SAFE_NAME.fullmatch(name) or name in {".", ".."} or ".." in name:
        fail(1, f"refusing release asset name {name!r}")

def check_url(url):
    if not isinstance(url, str) or re.search(r"[\x00-\x20]", url):
        fail(1, f"refusing download url {url!r}")
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if parts.username or parts.password or parts.fragment:
        fail(1, f"refusing download url {url!r}")
    if test_loopback and host in LOOPBACK and parts.scheme in {"http", "https"}:
        return
    if parts.scheme != "https" or host not in ALLOWED_HOSTS:
        fail(1, f"refusing download url host {host or url!r}")

with open(meta_path, encoding="utf-8") as fh:
    rel = json.load(fh)

assets = rel.get("assets") or []
tag = rel.get("tag_name") or ""
if not SAFE_NAME.fullmatch(tag):
    fail(1, f"refusing release tag {tag!r}")
if pin and tag != pin:
    fail(1, f"release tag {tag} does not match requested {pin}")

dist = bin_name.replace("-", "_")
versioned = re.compile(
    rf"^(?:{re.escape(bin_name)}|{re.escape(dist)})-"
    rf"[0-9][A-Za-z0-9.]*-{re.escape(arch)}-(?:unknown-linux-musl|linux-musl)$"
)
plain = {
    f"{bin_name}-{arch}-unknown-linux-musl",
    f"{dist}-{arch}-unknown-linux-musl",
}

def asset_matches(name):
    for ext in (".tar.xz", ".tar.gz"):
        if name.endswith(ext):
            stem = name[: -len(ext)]
            return stem in plain or versioned.fullmatch(stem) is not None
    return versioned.fullmatch(name) is not None

for item in assets:
    name = item.get("name") or ""
    if name:
        check_name(name)

candidates = []
for item in assets:
    name = item.get("name") or ""
    url = item.get("browser_download_url") or ""
    if not name or not asset_matches(name):
        continue
    check_url(url)
    candidates.append((name, url))

if not candidates:
    if tools_arg == "all" and not assets:
        json.dump({"status": "skip", "tag": tag, "detail": "no binary release assets published"}, sys.stdout)
        raise SystemExit(0)
    fail(1, f"no Linux {arch} release asset found in {tag}")
if len(candidates) != 1:
    names = ", ".join(sorted(name for name, _url in candidates))
    fail(2, f"expected exactly one Linux {arch} musl asset for {bin_name} in {tag}, found {len(candidates)}: {names}")

asset_name, asset_url = candidates[0]
sums_by_name = {}
for item in assets:
    sname = item.get("name") or ""
    surl = item.get("browser_download_url") or ""
    if not sname or not surl:
        continue
    sums_by_name[sname] = surl

sums_name = ""
sums_url = ""
for preferred in (f"{asset_name}.sha256", "SHA256SUMS", "sha256.sum", "sha256sums.txt"):
    if preferred in sums_by_name:
        sums_name = preferred
        sums_url = sums_by_name[preferred]
        break
if not sums_url:
    fail(1, f"no checksum asset found for {asset_name} in {tag}")
check_name(sums_name)
check_url(sums_url)
json.dump({
    "status": "ok",
    "tag": tag,
    "asset_name": asset_name,
    "asset_url": asset_url,
    "sums_name": sums_name,
    "sums_url": sums_url,
}, sys.stdout)
PY
    )"
    rc=$?
    set -e
    if (( rc != 0 )); then
        if [[ -s "$select_err" ]]; then
            cat "$select_err" >&2
        fi
        exit "$rc"
    fi

    local status
    status="$("$PYTHON3" -c 'import json,sys; print(json.load(sys.stdin)["status"])' <<<"$asset_info")"
    if [[ "$status" == "skip" ]]; then
        local detail
        detail="$("$PYTHON3" -c 'import json,sys; print(json.load(sys.stdin).get("detail",""))' <<<"$asset_info")"
        printf '    skipped %s (%s)\n' "$tool" "$detail" >&2
        return 0
    fi
    if [[ "$status" != "ok" ]]; then
        printf 'error: unexpected asset selection status %s\n' "$status" >&2
        exit 1
    fi

    local tag asset_name asset_url sums_url
    tag="$("$PYTHON3" -c 'import json,sys; print(json.load(sys.stdin)["tag"])' <<<"$asset_info")"
    asset_name="$("$PYTHON3" -c 'import json,sys; print(json.load(sys.stdin)["asset_name"])' <<<"$asset_info")"
    asset_url="$("$PYTHON3" -c 'import json,sys; print(json.load(sys.stdin)["asset_url"])' <<<"$asset_info")"
    sums_url="$("$PYTHON3" -c 'import json,sys; print(json.load(sys.stdin)["sums_url"])' <<<"$asset_info")"

    local tdir="$WORKDIR/$tool"
    mkdir -p "$tdir"
    local asset_tmp sums_tmp asset_eff sums_eff
    asset_tmp="$(mktemp --tmpdir="$tdir" asset.XXXXXX)"
    sums_tmp="$(mktemp --tmpdir="$tdir" sums.XXXXXX)"
    asset_eff="$("$CURL" --proto '=https' --proto-redir '=https' --tlsv1.2 --max-redirs 5 -fsSL \
        -o "$asset_tmp" -w '%{url_effective}' "$asset_url")"
    sums_eff="$("$CURL" --proto '=https' --proto-redir '=https' --tlsv1.2 --max-redirs 5 -fsSL \
        -o "$sums_tmp" -w '%{url_effective}' "$sums_url")"
    "$PYTHON3" - "$asset_url" "$asset_eff" "$sums_url" "$sums_eff" "${STACKHANDS_INSTALL_TEST_LOOPBACK:-0}" <<'PY'
import re, sys
from urllib.parse import urlsplit

test_loopback = sys.argv[5] == "1"
allowed = {
    "github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
    "api.github.com",
}
loopback = {"127.0.0.1", "localhost", "::1"}

def check(url):
    if not url or re.search(r"[\x00-\x20]", url):
        raise SystemExit(f"refusing download url {url!r}")
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if parts.username or parts.password or parts.fragment:
        raise SystemExit(f"refusing download url {url!r}")
    if test_loopback and host in loopback and parts.scheme in {"http", "https"}:
        return
    if parts.scheme != "https" or host not in allowed:
        raise SystemExit(f"refusing download url host {host or url!r}")

for url in sys.argv[1:5]:
    check(url)
PY

    local expected got
    expected="$("$PYTHON3" - "$sums_tmp" "$asset_name" <<'PY'
import re, sys

sums_path, asset_name = sys.argv[1:3]
with open(sums_path, encoding="utf-8") as fh:
    lines = [line.strip() for line in fh if line.strip()]

hex_re = re.compile(r"^[0-9a-fA-F]{64}$")
if len(lines) == 1 and hex_re.fullmatch(lines[0]):
    print(lines[0].lower())
    raise SystemExit(0)

for line in lines:
    parts = line.split(None, 1)
    if len(parts) != 2 or not hex_re.fullmatch(parts[0]):
        continue
    fname = parts[1].lstrip("*").lstrip("./")
    if fname == asset_name or fname.endswith("/" + asset_name):
        print(parts[0].lower())
        raise SystemExit(0)

raise SystemExit(f"no checksum entry for {asset_name} in {sums_path}")
PY
    )"
    got="$("$SHA256SUM" "$asset_tmp")"
    got="${got%% *}"
    if [[ "$got" != "$expected" ]]; then
        printf 'error: SHA-256 verification failed for %s\n' "$asset_name" >&2
        exit 1
    fi

    # The pinned digest comes from the caller, not from the release, so it
    # holds when the release and its checksum file are replaced together.
    local want="${PIN_SHA256[$tool]:-}"
    if [[ -n "$want" && "$got" != "$want" ]]; then
        printf 'error: %s has sha256 %s, expected %s; nothing was installed\n' \
            "$asset_name" "$got" "$want" >&2
        exit 1
    fi
    if [[ -n "$want" ]]; then
        printf '    sha256 matches the pinned value\n'
    fi

    if ! mv -n "$asset_tmp" "$tdir/$asset_name"; then
        printf 'error: could not keep verified asset %s\n' "$asset_name" >&2
        exit 1
    fi
    if [[ ! -f "$tdir/$asset_name" ]]; then
        printf 'error: refusing to replace an existing %s before install\n' "$asset_name" >&2
        exit 1
    fi

    # Build provenance is bound to this tag and this asset name. A failed
    # check leaves PREFIX untouched. Without gh, only an explicit digest pin
    # may continue.
    if [[ -n "$GH" ]]; then
        local attest="$tdir/attestation.json"
        if ! "$GH" attestation verify "$tdir/$asset_name" \
            --repo "stackhands/${tool}" \
            --signer-workflow "stackhands/${tool}/.github/workflows/release.yml" \
            --source-ref "refs/tags/${tag}" \
            --format json >"$attest"; then
            printf 'error: build provenance verification failed for %s; nothing was installed\n' \
                "$asset_name" >&2
            exit 1
        fi
        "$PYTHON3" - "$attest" "$tag" "$asset_name" <<'PY'
import json, sys

path, tag, asset_name = sys.argv[1:4]
want = f"refs/tags/{tag}"
with open(path, encoding="utf-8") as fh:
    data = json.load(fh)

refs = set()
names = set()

def walk(node):
    if isinstance(node, dict):
        source = node.get("sourceRef")
        if isinstance(source, str):
            refs.add(source)
        workflow = node.get("workflow")
        if isinstance(workflow, dict) and isinstance(workflow.get("ref"), str):
            refs.add(workflow["ref"])
        environment = node.get("environment")
        if isinstance(environment, dict):
            for key in ("github_ref", "sourceRef"):
                if isinstance(environment.get(key), str):
                    refs.add(environment[key])
        subject = node.get("subject")
        if isinstance(subject, list):
            for item in subject:
                if isinstance(item, dict) and isinstance(item.get("name"), str):
                    names.add(item["name"])
        if isinstance(node.get("name"), str) and "digest" in node:
            names.add(node["name"])
        for value in node.values():
            walk(value)
    elif isinstance(node, list):
        for value in node:
            walk(value)

walk(data)
bases = {name.rsplit("/", 1)[-1] for name in names}
if want not in refs:
    raise SystemExit(f"attestation for {asset_name} is not bound to {want}")
if asset_name not in names and asset_name not in bases:
    raise SystemExit(f"attestation subject does not name {asset_name}")
PY
    elif [[ -z "$want" ]]; then
        printf 'error: gh is required to verify build provenance for %s; nothing was installed\n' \
            "$asset_name" >&2
        exit 1
    else
        printf 'warning: gh not found; build provenance of %s was NOT verified\n' "$asset_name" >&2
    fi

    local installed=0
    case "$asset_name" in
        *.tar.xz|*.tar.gz)
            local xdir="$tdir/extract"
            mkdir -p "$xdir"
            local members="$tdir/members.nul"
            "$PYTHON3" - "$tdir/$asset_name" "$xdir" "$allow" "$members" <<'PY'
import os, stat, sys, tarfile

archive, dest, allow_csv, out_path = sys.argv[1:5]
allow = {name for name in allow_csv.split(",") if name}

def refuse(msg):
    print(msg, file=sys.stderr)
    raise SystemExit(1)

def member_name_ok(name):
    if not name or name.startswith("/") or name.startswith("\\") or "\\" in name:
        return False
    parts = name.split("/")
    return all(part not in {"", ".", ".."} for part in parts)

mode = "r:xz" if archive.endswith(".tar.xz") else "r:gz"
with tarfile.open(archive, mode) as tf:
    usable = []
    seen = set()
    for member in tf.getmembers():
        name = member.name
        if not member_name_ok(name):
            refuse(f"refusing archive member {name!r}")
        if member.issym() or member.islnk() or member.isdev() or member.isfifo():
            refuse(f"refusing special archive member {name!r}")
        if not (member.isdir() or member.isreg()):
            refuse(f"refusing special archive member {name!r}")
        if not member.isreg():
            continue
        base = os.path.basename(name)
        executable = bool(member.mode & 0o111)
        if executable and base not in allow:
            refuse(f"refusing unexpected executable member {base}")
        if base not in allow:
            continue
        if base in seen:
            refuse(f"refusing duplicate archive member {base}")
        seen.add(base)
        usable.append(member)
    if not hasattr(tarfile, "data_filter"):
        refuse("refusing to extract without tarfile data filter")
    tf.extractall(dest, members=usable, filter="data")

paths = []
for member_name in sorted(seen):
    found = None
    for dirpath, _dirnames, filenames in os.walk(dest):
        if member_name in filenames:
            candidate = os.path.join(dirpath, member_name)
            if os.path.islink(candidate) or not os.path.isfile(candidate):
                refuse(f"refusing extracted member {member_name}")
            found = candidate
            break
    if found is None:
        refuse(f"archive member {member_name} was not extracted")
    paths.append(found)
with open(out_path, "wb") as fh:
    for path in paths:
        fh.write(path.encode("utf-8") + b"\0")
PY
            local saw_primary=0
            while IFS= read -r -d '' exe; do
                local exe_name
                exe_name="$(basename "$exe")"
                case ",${allow}," in
                    *",${exe_name},"*) ;;
                    *)
                        printf 'error: %s contains unexpected executable %s\n' "$asset_name" "$exe_name" >&2
                        exit 1
                        ;;
                esac
                "$INSTALL_BIN" -m 0755 "$exe" "$PREFIX/$exe_name"
                printf '    installed %s -> %s/%s\n' "$exe_name" "$PREFIX" "$exe_name"
                installed=$((installed + 1))
                if [[ "$exe_name" == "$bin" ]]; then
                    saw_primary=1
                fi
            done <"$members"
            if (( ! saw_primary )); then
                printf 'error: binary %s not found inside %s\n' "$bin" "$asset_name" >&2
                exit 1
            fi
            ;;
        *)
            "$INSTALL_BIN" -m 0755 "$tdir/$asset_name" "$PREFIX/$bin"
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
