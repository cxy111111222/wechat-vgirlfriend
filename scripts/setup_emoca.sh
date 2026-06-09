#!/usr/bin/env bash
set -euo pipefail

CONDA_ENV="${1:-emoca}"

if ! command -v conda >/dev/null 2>&1; then
  echo "conda not found. Install Miniconda/Anaconda first." >&2
  exit 1
fi

PYTHON_PATH="$(conda run -n "$CONDA_ENV" which python 2>/dev/null || true)"
if [[ -z "$PYTHON_PATH" ]]; then
  echo "Conda env '$CONDA_ENV' not found." >&2
  exit 1
fi

echo "EMOCA_PYTHON=$PYTHON_PATH"
echo "Verify with:"
echo "\"$PYTHON_PATH\" -c 'import torch; print(torch.__version__)'"
