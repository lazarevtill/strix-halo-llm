#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"

METHOD="brew"
DEST="${REPO_ROOT}/bin"
BUILD="latest"
FORCE=0

usage() {
  cat <<'EOF'
fetch-llamacpp.sh (macOS) — install llama.cpp with Metal support (DRAFT)

      --method brew|release   how to install       (default: brew)
  -b, --build TAG             build tag for --method release (default: latest)
  -d, --dest DIR              unpack target for --method release (default: <repo>/bin)
      --force                 replace an existing install
  -h, --help

  brew     Install the Homebrew formula and use the binaries on PATH.
  release  Download a macOS arm64 archive into a dedicated directory.
           Current tar archives need Python 3 with tarfile.data_filter.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --method)   METHOD="$2"; shift 2 ;;
    -b|--build) BUILD="$2"; shift 2 ;;
    -d|--dest)  DEST="$2"; shift 2 ;;
    --force)    FORCE=1; shift ;;
    -h|--help)  usage; exit 0 ;;
    *) echo "unknown option: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ "$METHOD" == "brew" ]]; then
  command -v brew >/dev/null 2>&1 || {
    echo "Homebrew not found. Install it from https://brew.sh, or use --method release" >&2
    exit 1; }
  echo "installing llama.cpp via Homebrew (Metal is on by default)"
  brew install llama.cpp
  echo
  llama-server --version 2>&1 | head -n 6 | sed 's/^/  /' || true
  cat <<EOF

llama-server is on your PATH.

The other scripts in this repo look for bin/llama-server. Point them at the brew
copy instead of copying the binary around:

  export LLAMA_BIN="\$(command -v llama-server)"

next:  ${SCRIPT_DIR}/run-solo.sh --dry-run
EOF
  exit 0
fi

# ---- release download -------------------------------------------------------
[[ "$METHOD" == "release" ]] || { echo "Choose --method brew or release" >&2; exit 2; }
[[ "$(uname -m)" == "arm64" ]] || { echo "The release requires Apple Silicon" >&2; exit 2; }
exec python3 "$SCRIPT_DIR/../fetch_release.py" "$BUILD" macos "$DEST" "$FORCE"
