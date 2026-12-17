#!/usr/bin/env bash
# Run from the simulator root after Phase 3, with the frozen local checkpoints.
set -euo pipefail
base=${1:?Phase 3 output directory required}
out=${2:?Fresh destination required}
py=${VIPA_PYTHON:-../alibaba-trace/.venv/bin/python}
export PYTHONPATH="$PWD/src:$PWD/.venv/lib/python3.12/site-packages:$PWD/experiments"
export OPENBLAS_NUM_THREADS=1 MPLCONFIGDIR="$PWD/.mplconfig"
"$py" -B experiments/phase3b/test_protocol.py
sha256sum --check --quiet "$base/inputs.sha256"
(cd "$base" && sha256sum --check --quiet outputs.sha256)
"$py" -B experiments/phase3b/run.py "$base" "$out"
for seed in baseline 42 43 44; do
    for warm in 60 0; do
        "$py" -B experiments/phase3b/run.py "$base" "$out" "$seed" "$warm"
    done
    if [[ "$seed" != baseline ]]; then
        "$py" -B experiments/phase3b/run.py "$base" "$out" "$seed" 60 swap
    fi
done
"$py" -B experiments/phase3b/analyze.py "$base" "$out"
manifest="$PWD/experiments/phase3b/reference.sha256"
(cd "$out" && sha256sum --check "$manifest")
