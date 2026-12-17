# Phase 4 analysis plan

Retrospective experiments on the same eight series. Preserve Phase 3B's validation choice (minimum five-step peak MAE over 94 vectors, ties Persistence then Hourly then TCN), workloads, seeds 42–44 and simulator seed 42. No parameter selection based on test performance.

* Score 422–521, 522–621 and 622–721 separately, with 60-window warm-up, preserving absolute phase. For first test target S, fit up to S−99 inclusive. Reserve the following 98 observations for validation, with all five targets in the block. Refit the earlier two folds independently. Use the frozen Phase 3 weights for the final fold. Compare Persistence, Hourly, TCN, validation selection and Reactive in each of the four scenarios. Include local-only controls for the proactive methods and Reactive. Each fold has its own calibration and training prefix.
* On the last fold, keep the ordinary 0.5 gate and 0.60 utilization target except for one-factor sweeps. Test 4, 6 and 8 CPU cores per worker with unchanged RAM and deployment limits. As a separate capacity control, assign all workers to home clusters and disable help, dividing workers evenly between the two owners for the split case. This gives equal physical capacity, with fixed partitions in the split case. Compare to ordinary vicinity placement. Also vary intercluster links over 1, 5, 25 and 50 ms.
* Compare gate thresholds 0 (always trust), 0.25, 0.5, 0.75 and 1.0. For actual allocation matching use utilization targets 0.40, 0.50, 0.60, 0.70, 0.79. For each scenario, seed and pair of methods, retain the pair of grid points with smallest symmetric relative CPU difference, breaking ties by total distance from default then lower targets in method order. Require a gap of at most 2%. Publish coverage, unmatched cases, RAM differences and all grid points. This descriptive matching uses observed CPU only. It is not a deployable tuning rule. Also report comparisons at the same utilization setting.
* For common controls use the Phase 3B outputs after fingerprint checks. Average scenarios equally and then seeds equally. Treat seed variability separately from workload variation. The confidence measure and SLA miss metric retain the simulator's definitions.

The simulator requires the utilization target to be strictly below the 0.80 scale-up threshold. We corrected the planned upper grid endpoint from 0.80 to 0.79 before matching.

## Replay

Use sibling repositories HierarchicalEdgeSim and alibaba-trace with the Phase 3 environments and trusted checkpoints. Reproduce Phase 3 in results/phase3 and Phase 3B in results/phase3b first if necessary. The scripts require the original path layout. The working files of the earlier experiments are unchanged. From the simulator root use a new output directory.

```bash
bash experiments/phase4/run.sh results/phase4-repeat
```

The launcher checks the previous inputs and outputs, fits the 48 earlier models, runs design tests, simulates the three folds, recalculates metrics, compares numerical fingerprints and draws figures. Independent jobs can run concurrently. Every model fit uses one PyTorch CPU thread. The first run used six simultaneous fits, then four workers on the last fold and three workers per earlier fold. The launcher limits simultaneous fits to three. Reusing a partial destination directly with run.py skips existing run scores. Use a fresh destination for an independent replication.

Use Python 3.12 and the packages in the Phase 1 requirements of the two repositories. VIPA_PYTHON may point to a combined environment. The fingerprint comparison is byte-exact and can be sensitive to library or platform changes.

## Controls

|First test target|Training observations|Validation targets|Warm-up|Scored targets|
|---:|---|---|---|---|
|422|1–323|324–421|362–421|422–521|
|522|1–423|424–521|462–521|522–621|
|622|1–523|524–621|562–621|622–721|

For first scored target S, training origins run from 60 through S−104 and validation origins from S−99 through S−6. At each origin, the five targets are strictly subsequent. Warm-up uses the last 60 observed counts in the development prefix. No simulation state is transferred between folds. Earlier test observations can enter later training or validation blocks. No time vector straddles a split within a fold. All models use training-only bounds. The refit code in alibaba-trace/src/train_rolling.py retains the Phase 3 training loop with variable boundaries. The selected map is recomputed separately for every fold. The terminal map is checked against Phase 3B.

For the primary temporal experiment there are 216 runs (three folds, four scenarios, nine policy and seed combinations, local and vicinity). The final fold adds 36 fixed-pool runs, 72 reduced-CPU runs, 108 changed-delay runs, 128 changed-utilization runs and 128 changed-gate runs. All 688 runs score 100 windows following a 60-window warm-up. The default is reused across sweeps. Validation includes the 88 ordinary warm and open-gate runs already reported in Phase 3B.

* local suppresses the help round and keeps the original ownership partitions. pool also suppresses help but makes the entire inventory available to home clusters. Pooling merges all workers into c1 except in the split scenario, where each owner has one original worker plus two reassigned workers. Worker IDs, seed placements and total physical CPU and RAM are retained. Reassigned workers have local latency. This compares against a static reallocation of workers.
* The selector and TCN use the same numeric controller parameters as Persistence with the sensing backend replaced in memory. Gate overrides are also applied in memory. The YAML alone does not encode the full setup. The no-gate condition always trusts available forecasts. Threshold 1 accepts perfect confidence including the first forecast.
* In matched-summary.csv, delta is right minus left and right_wins counts strictly lower drop rates beyond a 0.0000001 percentage point tolerance. Matched seeds are averaged within a scenario, then represented scenarios are weighted equally. Each pair has its own support. A baseline without training randomness is shared across seeds. The symmetric CPU gap is 200 times the absolute difference divided by the sum. Matching does not equalize RAM, peak CPU or time-varying placements.
* The simulator records processing-time misses plus drops. Peer latency contributes to mean delay. As a separate post hoc diagnostic, network.py reconstructs a network-inclusive one-second deadline using the logged offered mix. Per replica, count drops plus served demand multiplied by exp(−(1−network delay)/mean sojourn) in seconds. All links are below one second. A zero wait contributes no additional misses. No controller observes the recomputation.

## Outputs

- scores.csv stores all service and scenario results, including the physical limit, peak allocation and authorization counts for each run total. macro.csv, scenarios.csv and seeds.csv retain different groupings. period-means.csv averages the three test intervals equally.
- fits.csv and choices.csv record the scaling bounds, selected epochs and validation decision for each service, seed and period.
- matched.csv includes all candidate pairs, even those outside tolerance. matched-summary.csv aggregates only eligible matches.
- links.csv and link-means.csv distinguish simulator and network-inclusive miss rates. gate and robustness figures are regenerated from macro.csv.
- reference.sha256 pins the eleven numerical tables. Earlier checkpoints, raw replay logs and rendered plots are stored outside Git.
