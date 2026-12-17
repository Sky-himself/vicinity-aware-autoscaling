# Phase 3B protocol

Use the 24 frozen Phase 3 models and fixed controller parameters. This exploratory follow-up was designed after seeing Phase 3. It does not create a new holdout.

1. For each service and seed, select the minimum mean absolute error of predicted versus observed five-window maxima over 94 complete validation vectors (origins 523–616, targets 524–621). Resolve exact ties in order Persistence, Hourly, TCN. Keep each choice fixed across scenarios, start conditions and placement modes. No evaluation targets enter the rule. Model checkpoint selection already used this validation interval.
2. For each of four scenarios and warm-ups of 60 and zero, replay Reactive, Persistence, Hourly, TCN and the selected predictor with and without the vicinity help round. Include seeds 42, 43 and 44 for both learned and selected methods. Keep the topology and worker budgets fixed. Local mode converts outstanding help into unmet demand and never allocates outside the home cluster. This comparison includes access to additional workers. It cannot establish superiority to a capacity-matched centralized optimizer.
3. Separately force the confidence gate open for Hourly and TCN with the primary 60-window warm-up and vicinity enabled. Compare peak errors, gate acceptance and service-level request losses. Use actual observations for history and preserve time offsets.
4. Score windows 622–721. Average scenarios equally and retain all seeds. Report drop and miss rates alongside mean allocated CPU, RAM and delay. Use paired changes in percentage points for rates, positive local minus vicinity values indicate reduced loss. Use the seed range and cold start to assess robustness. No tuning on these outcomes. Treat the repeated seeds as training variability on one workload.

## Reproduce

From HierarchicalEdgeSim revision 9722cfe plus this experiment folder, use the Phase 3 environment and the full local Phase 3 output directory. Use trusted checkpoints only. Supply a fresh destination.

```bash
bash experiments/phase3b/run.sh results/phase3 results/phase3b-repeat
```

The original jobs ran in separate processes for different seeds. The launcher executes jobs sequentially. The frozen Phase 3 inputs and outputs are checksum-checked before selection. The numerical CSV fingerprints are compared after scoring in the original environment. The training repository remains at 035e369. No parameter updates are performed.

The runner uses the Persistence configuration as the common proactive controller. It replaces the sensing predictor in memory and sets the absolute time offset. The TCN configurations have the same numeric parameters. The generated YAML alone does not encode these overrides. Mode local replaces the help resolver, mode vicinity uses the normal resolver, and mode open forces trust after history fills. Checks cover every tick including warm-up. The phase3b results folder stores controller logs and per-job gate observations.

After inspecting the main comparisons, we added 24 exploratory one-service swaps for the warm start, with the normal gate and vicinity mode. hourly588 uses Hourly for MS_588 and TCN elsewhere. tcn150 uses TCN for MS_150 and Hourly elsewhere. These follow-ups are separate from the predefined selection rule.

## Tables

- selection.csv contains the validation peak errors and selected methods. The map is fixed before any simulation. The protocol was chosen retrospectively.
- scores.csv lists primary and gate runs. paired.csv subtracts vicinity rates from local rates, and local CPU from vicinity CPU. remote_cores measures mean allocated cores outside the home cluster.
- macro.csv averages equally over four scenarios and all applicable seeds. scenarios.csv and seeds.csv retain one dimension. services.csv includes each service and the full scenario under all.
- diagnostics.csv and gate-by-seed.csv summarize warm-start forecasts. trusted counts forecasts passing the threshold at 100 origins 621–720. It does not count executed resizes. Signed bias is predicted minus actual peak over the 96 complete vectors. Shortfall and excess are the average positive deficits and surpluses of the gated sizing signal relative to future peak demand. The signal uses the larger of observed and forecast peak demand when trusted and current demand otherwise. It excludes headroom factors, cooldowns and physical capacity limits.
- contributions.csv apportions the macro drop percentage using each scenario's total demand as denominator. Absent services contribute zero. swaps.csv and swap-means.csv contain the exploratory comparisons.
