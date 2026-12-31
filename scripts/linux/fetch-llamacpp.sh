#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"

BUILD="latest"
DEST="${REPO_ROOT}/bin"
BACKEND="vulkan"
FORCE=0

usage() {
  cat <<'EOF'
fetch-llamacpp.sh — download a prebuilt llama.cpp release into bin/ (DRAFT)

  -b, --build TAG     binary or stable tag     (default: latest)
      --backend NAME  vulkan | cpu             (default: vulkan)
  -d, --dest DIR      unpack target            (default: <repo>/bin)
      --force         replace an existing install
  -h, --help

Use a dedicated directory per build. Current tar archives need Python 3 with tarfile.data_filter.

Vulkan needs a working Vulkan loader and an AMD/Intel/NVIDIA ICD:
  Debian/Ubuntu:  sudo apt install libvulkan1 mesa-vulkan-drivers vulkan-tools
  Fedora:         sudo dnf install vulkan-loader mesa-vulkan-drivers vulkan-tools
  Arch:           sudo pacman -S vulkan-icd-loader vulkan-radeon vulkan-tools
Check device detection with vulkaninfo --summary.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    -b|--build)   BUILD="$2"; shift 2 ;;
    --backend)    BACKEND="$2"; shift 2 ;;
    -d|--dest)    DEST="$2"; shift 2 ;;
    --force)      FORCE=1; shift ;;
    -h|--help)    usage; exit 0 ;;
    *) echo "unknown option: $1" >&2; usage; exit 2 ;;
  esac
done

case "$BACKEND" in
  vulkan|cpu) ;;
  *) echo "Choose --backend vulkan or cpu" >&2; exit 2 ;;
esac
exec python3 "$SCRIPT_DIR/../fetch_release.py" "$BUILD" "$BACKEND" "$DEST" "$FORCE"
