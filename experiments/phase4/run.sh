#!/usr/bin/env bash
# Run from the simulator root after Phases 3 and 3B.
set -euo pipefail
out=${1:?Fresh destination required}
py=${VIPA_PYTHON:-../alibaba-trace/.venv/bin/python}
export MPLCONFIGDIR="$PWD/.mplconfig" OPENBLAS_NUM_THREADS=1
sha256sum --check --quiet results/phase3/inputs.sha256
(cd results/phase3 && sha256sum --check --quiet outputs.sha256)
(cd results/phase3b && sha256sum --check --quiet ../../experiments/phase3b/reference.sha256)
mkdir "$out"
"$py" -B ../alibaba-trace/src/test_rolling.py
for start in 422 522; do
    pids=()
    for seed in 42 43 44; do
        "$py" -B ../alibaba-trace/src/train_rolling.py "$out/models" "$seed" "$start" > "$out/train-$start-$seed.log" &
        pids+=("$!")
    done
    for pid in "${pids[@]}"; do wait "$pid"; done
done
export PYTHONPATH="$PWD/src:$PWD/.venv/lib/python3.12/site-packages:$PWD/experiments"
"$py" -B experiments/phase4/test_design.py
for start in 622 422 522; do
    "$py" -B experiments/phase4/run.py "$out" "$start"
done
"$py" -B experiments/phase4/network.py "$out"
"$py" -B experiments/phase4/analyze.py "$out"
manifest="$PWD/experiments/phase4/reference.sha256"
(cd "$out" && sha256sum --check "$manifest")
"$py" -B experiments/phase4/plot.py "$out"
