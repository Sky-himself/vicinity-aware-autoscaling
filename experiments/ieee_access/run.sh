#!/usr/bin/env bash
# Invoke from anywhere. Outputs must point to a new directory.
set -eu
root="$(cd "$(dirname "$0")/../.." && pwd)"
python="${VIPA_PYTHON:-$root/../alibaba-trace/.venv/bin/python}"
export PYTHONPATH="$root/src:$root/.venv/lib/python3.12/site-packages"
export MPLCONFIGDIR="$root/.mplconfig"
exec "$python" -B "$root/experiments/ieee_access/run.py" "$@"
