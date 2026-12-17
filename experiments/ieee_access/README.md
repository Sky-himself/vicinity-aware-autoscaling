# ViPA · IEEE Access baseline

This directory records the December 17, 2026 research baseline. It reproduces the scores of the audited manuscript, including its known defects. Keep the reference CSVs fixed during revisions. The paper describes a same-trace experiment. No retraining takes place here.

## Reproduce

Run from the HierarchicalEdgeSim repository root under Ubuntu. Place alibaba-trace next to it. Each command needs a fresh output path.

```bash
bash experiments/ieee_access/run.sh results/reproduction-01
bash experiments/ieee_access/run.sh --strict results/design-check-01
```

The launcher uses the training environment for PyTorch and the simulator environment for PyYAML and plotting. On this machine the configuration was Python 3.12.3, CPU inference, PyTorch 2.7.1+cu118, NumPy 2.5.3, Matplotlib 3.11.2 and PyYAML 6.0.3. To use a combined environment set VIPA_PYTHON to its absolute Python path. No virtual environment is archived. The code assumes the two repository names, original input directory layout, config IDs and workload lengths. Do not use Python optimization flags. Only load trusted checkpoints.

|Project|Original revision|Starting branch|
|---|---|---|
|HierarchicalEdgeSim|9766445b7230acc33eda5daf04c825bd1db297c4|main|
|alibaba-trace|5ca884184265da6ad81f2d59091cbed46e3973a3|tcn-only|

Both local revision branches are named codex/ieee-access-revision. The baseline CSVs come from the original audit. reference/verify.csv pins the 35 scenario IDs and historical run IDs. The program regenerates logs independently of any existing results tree. It never picks the newest directory.

## Verify the frozen baseline

From the simulator root, with both repositories on their Phase 1 revisions,
run the following before making changes. The checksum list covers the archived
research inputs, replay scripts, reference CSVs, training-side checkpoint
copies, baseline summary and authorization counts. It excludes documentation,
virtual environments, machine paths and generated logs.

```bash
sha256sum --check --quiet experiments/ieee_access/reference/phase1.sha256
```

The [summary](reference/summary.json) and [writer checks](reference/authorization.csv)
were identical in the original replay and the recovery run. The latter used
freshly extracted source archives without the original results directory.
The 10,211 authorization checks used the resolved actor. No writes were denied.
The false design result records the known Phase 1 failures.

Keep this manifest fixed. Later simulator or training edits should produce
checksum differences. Compare subsequent outputs against the baseline CSVs.
Use a new directory under results/ for every run. Private manuscript files,
archive ZIPs and per-replica logs are kept outside version control.

For a single Python 3.12 environment, install the replay dependencies and
set VIPA_PYTHON to that interpreter. The requirements file records the direct
versions used for replay. The existing two-environment launcher also works.

```bash
python3.12 -m venv .venv-replay
.venv-replay/bin/python -m pip install -r experiments/ieee_access/requirements.txt
VIPA_PYTHON="$PWD/.venv-replay/bin/python" bash experiments/ieee_access/run.sh results/replay-clean
```

## Interpretation

- Exit 0 means the reference comparisons passed and no additional hard errors were detected. Inspect summary.json for the separate design result. Exit 2 from a completed strict replay means the known home-placement or rejected-action checks failed. Exit 1 includes baseline differences or execution failures. After a deliberate algorithm change review differences.json even when the design checks pass.
- Baseline counts are 38 service-windows without a home replica and 142 rejected actions. Constraint checks cover every serving tick in the 35 main configurations, including warm-up. Extra sweep, hourly and gate runs are aggregate comparisons. The ownership check intercepts the simulator's authorization decision and verifies the resolved actor against the host cluster. It does not prove authentication or distributed isolation.
- Inputs are fingerprinted in inputs.json. For all reference CSV comparisons, numbers use absolute tolerance 0.000001, while manuscript cells use displayed precision. New runs are checked against frozen values, not newly edited manuscript text. Table 3 uses last-observed origins 621–716 for one-step targets 622–717. Columns p, h and t denote persistence, hourly and TCN. All metrics use seed 42. The synthetic interval is 1–400. The Alibaba interval is 61–721 with a descriptive final slice 622–721. Full-trace normalization is unchanged.
- The 35 cases cover configurations 16–19, 22–30 and 33–54. Model copies are checked against training data, and the forecast script validates the eight exports against the processed dataset. Additional runs include four hourly series replays, 12 persistence targets and eight confidence threshold cases. Per-run and per-service results are in metrics.csv. Aggregate CPU and RAM are allocations. The counterfactual Eq. 15 column is for diagnosing the draft only.
- Tables 3–5 are generated as numerical CSVs and plain LaTeX tabular fragments. Figures 3–6 are regenerated as PDF and PNG plots. The conceptual diagrams, literature matrix, notation and final IEEE styling remain in the manuscript. The script creates analysis outputs and does not rewrite the paper.
- Test the simulator in the same environment with the command below.

```bash
PYTHONPATH="$PWD/src:$PWD/.venv/lib/python3.12/site-packages" ../alibaba-trace/.venv/bin/python -B -m pytest -q
```
