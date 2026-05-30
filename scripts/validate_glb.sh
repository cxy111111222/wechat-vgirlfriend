#!/usr/bin/env bash
# Phase 1+: run glTF validator on exported GLB
set -euo pipefail
GLB="${1:-}"
if [[ -z "$GLB" || ! -f "$GLB" ]]; then
  echo "Usage: $0 path/to/preview.glb"
  exit 1
fi
echo "TODO: integrate @gltf-transform/cli or gltf-validator for $GLB"
