# Phase 3 temporal evaluation

Use the sibling repositories HierarchicalEdgeSim and alibaba-trace. Run from the simulator root under Ubuntu with a fresh destination. The original Phase 1 and Phase 2 runs and checkpoints remain separate.

```bash
bash experiments/temporal.sh results/phase3-repeat
```

The launcher uses Python 3.12 in ../alibaba-trace/.venv for training and adds the simulator environment's packages for replay. See both repositories' Phase 1 requirements for direct versions. VIPA_PYTHON can point to a combined Python 3.12 environment. The scripts require assertions and trusted local model files. Each job uses one PyTorch CPU thread. The recorded experiment ran independent seeds and initial conditions in separate processes. The launcher runs those same jobs sequentially.

## Protocol

This retrospective check uses the same eight services, traces and model families as the manuscript. Earlier analysis involved these traces. Do not describe the last block as an untouched dataset or infer deployment performance on new days. Source counts come from traces/alibaba. The Phase 1 comparison verified those exports against total_requests in the processed dataset. No normalized column or prior model weights are read by training.

|Block|Origins, inclusive|Five-step targets covered|Vectors|
|---|---|---|---:|
|Training|60–518|61–523|459|
|Validation|523–616|524–621|94|
|Test|621–716|622–721|96|

An origin is the last observed one-based window. Inputs are the preceding 60 observations including the origin. Remove four boundary-crossing origins at each split. Target vectors overlap within blocks. One-step MAE also uses the 100 origins 621–720 to cover all test observations. The peak metric is mean absolute error between the two five-step maxima. Persistence repeats the last observed count. Hourly repeats the corresponding five values from 60 windows earlier. Forecast errors use ungated predictions.

Fit min and max per service on windows 1–523. Clip input levels and the forecast anchor to that range. Invert normalized deltas with the training span and floor predicted counts at zero. Retain raw validation and test observations and raw persistence values even outside the training range. All five-step targets used for fitting lie inside the training extrema.

Training seeds are 42, 43 and 44. Use the same residual TCN, sampler weights, optimizer, learning rate and stopping rules as the source training routines. MS_150, MS_205 and MS_460 use rebound channels with thresholds of 8000, 4000 and 4000 counts respectively. Their validation score adds relative rise-peak MAE, relative one-step MAE and positive calm peak bias divided by 4000. Use 1 for the rise term if there are no validation rises. Other services use cyclic features and relative one-step MAE. Select each checkpoint on validation alone. Retain all seeds. No choice of seed or controller parameter is made on test results.

## Replay

The primary run initializes each policy from the configured seed replicas at window 562, then supplies 60 warm-up observations through window 621. The first forecast can affect 622. The confidence gate has no matured forecast errors when it first opens. A second run initializes at window 622 with no history, so its first forecast can affect 682. The absolute cyclic phase is preserved in both cases. Warm-up uses observations available by the scoring boundary with already selected models. No simulation state carries over from the historical replay.

Use the original configuration groups 33–37, 50–54, 38–42 and 43–47. The hourly control replaces only the Persistence predictor. The simulation seed stays at 42. Four scenarios, five controls and three fitted TCN variants under each of two initial conditions give 64 runs. Score only windows 622–721. Verify demand, placement, capacity, bounds, single-writer authorization, duplicate mutations and action results across every replay including warm-up.

## Outputs

- fit.csv and model meta.json record the extrema, out-of-range counts, selected epochs and validation scores.
- predictions.csv stores every evaluable origin and horizon. forecast.csv separates seeds and service-mae.csv averages seeds.
- simulation.csv gives individual runs. by-service.csv averages training seeds within each scenario. by-seed.csv averages the four scenarios equally for each seed. macro.csv then averages seeds. Each scenario rate uses offered demand as its denominator.
- inputs.sha256 is relative to the simulator root. outputs.sha256 is relative to the output directory. It covers model weights, metadata, action logs and aggregate CSVs. Use the committed phase3 fingerprint file for comparison of numerical outputs in the same environment. Byte matching can be affected by software and platform differences.

```bash
(cd results/phase3-repeat && sha256sum --check ../../experiments/phase3.sha256)
```
