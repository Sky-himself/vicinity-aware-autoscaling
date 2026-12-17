#!/usr/bin/env bash
# Run from the simulator repository root with a fresh destination.
set -euo pipefail
out=${1:?Supply a fresh results directory}
py=${VIPA_PYTHON:-../alibaba-trace/.venv/bin/python}
export MPLCONFIGDIR="$PWD/.mplconfig" OPENBLAS_NUM_THREADS=1
mkdir "$out"
"$py" -B ../alibaba-trace/src/test_temporal.py
for seed in 42 43 44; do
    "$py" -B ../alibaba-trace/src/train_temporal.py "$out/models" "$seed"
done
export PYTHONPATH="$PWD/src:$PWD/.venv/lib/python3.12/site-packages"
for job in baseline 42 43 44; do
    for warm in 60 0; do
        "$py" -B experiments/temporal.py "$out" "$job" "$warm"
    done
done
"$py" -B experiments/temporal_scores.py "$out"
sha256sum --check --quiet "$out/inputs.sha256"
(cd "$out" && sha256sum --check --quiet outputs.sha256)
