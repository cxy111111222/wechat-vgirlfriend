#!/usr/bin/env bash
set -euo pipefail

GLB_PATH="${1:-}"
if [[ -z "${GLB_PATH}" ]]; then
  echo "usage: ./scripts/validate_head_glb.sh /path/to/head.glb" >&2
  exit 2
fi

if [[ ! -f "${GLB_PATH}" ]]; then
  echo "missing file: ${GLB_PATH}" >&2
  exit 2
fi

SIZE="$(wc -c <"${GLB_PATH}")"
if [[ "${SIZE}" -lt 500000 ]]; then
  echo "FAIL: glb too small (${SIZE} bytes)"
  exit 1
fi

echo "OK: ${GLB_PATH} (${SIZE} bytes)"
