#!/usr/bin/env bash
# Offline only. Syntax checks never execute the launchers.
set -euo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
for name in run-solo bench-big bench-spec; do
  bash -n "$root/scripts/linux/$name.sh"
done
printf '%s\n' 'Linux launchers parsed. Checking shared scoring rules offline.'
exec python3 -IB -X utf8 "$root/evals/test-rescore.py"
