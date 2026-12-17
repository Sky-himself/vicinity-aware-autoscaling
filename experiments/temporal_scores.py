"""Score each frozen model through the simulator's inference implementation."""
import csv
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean

import torch
from temporal import SCENARIOS, SEEDS, SERVICES, TcnDeltaPredictor, series, write


def aggregate(rows, keys, fields):
    groups = defaultdict(list)
    for r in rows:
        groups[tuple(r[k] for k in keys)].append(r)
    return [dict(zip(keys, key), **{k: mean(float(x[k]) for x in data) for k in fields})
            for key, data in groups.items()]


def forecast(root):
    errors, fits, predictions = [], [], []
    for n in SERVICES:
        ms = f"ms{n}"
        y = series(n)
        for seed in ("baseline", *SEEDS):
            if seed != "baseline":
                folder = root / "models" / str(seed) / ms
                model = TcnDeltaPredictor.from_model_dir(folder)
                lo, hi = model.load_min, model.load_max
                assert (lo, hi) == (min(y[:523]), max(y[:523]))
                train = model.meta["train"]
                assert train["seed"] == seed and model.meta["msname"] == f"MS_{n}"
                fits.append(dict(service=ms, seed=seed, encoding=model.time_encoding,
                                 low=lo, high=hi, selected=train["chosen_epoch"],
                                 epochs=len(train["history"]), val_score=train["score"],
                                 validation_outside=sum(not lo <= v <= hi for v in y[523:621]),
                                 test_outside=sum(not lo <= v <= hi for v in y[621:])))
            methods = ["persistence", "hourly"] if seed == "baseline" else ["tcn"]
            for policy in methods:
                err = defaultdict(list)
                for t in range(621, 721):
                    seq = y[t-60:t]
                    if policy == "tcn":
                        pred = [60*v for v in model.predict_horizon(
                            [v/60 for v in seq], time_ticks=list(range(t-60, t)), counts=seq)]
                    elif policy == "hourly":
                        pred = seq[:5]
                    else:
                        pred = [seq[-1]] * 5
                    assert len(pred) == 5
                    truth = y[t:t+5]
                    err["one_step_100"].append(abs(truth[0] - pred[0]))
                    if len(truth) == 5:
                        err["peak_96"].append(abs(max(truth)-max(pred)))
                    for h, actual in enumerate(truth, 1):
                        predictions.append(dict(service=ms, policy=policy, seed=seed,
                                                origin=t, horizon=h, target=t+h,
                                                actual=actual, predicted=pred[h-1]))
                        if len(truth) == 5:
                            err[f"h{h}_96"].append(abs(actual-pred[h-1]))
                errors.append(dict(service=ms, policy=policy, seed=seed,
                                   **{k: mean(vals) for k, vals in err.items()}))
    assert len(predictions) == 8 * 5 * 490
    write(root / "predictions.csv", predictions)
    write(root / "fit.csv", fits)
    write(root / "forecast.csv", errors)
    write(root / "service-mae.csv", aggregate(errors, ["service", "policy"], list(errors[0])[3:]))


def report(root):
    rows = []
    for job in ("baseline", *SEEDS):
        for warm in (60, 0):
            with (root / f"{job}-{warm}" / "scores.csv").open() as f:
                data = list(csv.DictReader(f))
            assert all(r["seed"] == str(job) and int(r["warmup"]) == warm for r in data)
            rows.extend(data)
    totals = [r for r in rows if r["service"] == "all"]
    assert len(totals) == 64
    assert len({(r["scenario"], r["policy"], r["seed"], r["warmup"]) for r in totals}) == 64
    for s in SCENARIOS:
        assert len({r["offered"] for r in totals if r["scenario"] == s}) == 1
    fields = ["drop_pct", "miss_pct", "cores", "MB", "mean_ms"]
    write(root / "simulation.csv", rows)
    write(root / "by-service.csv", aggregate(rows, ["warmup", "scenario", "service", "policy"], fields))
    macro = aggregate(totals, ["warmup", "policy", "seed"], fields)
    write(root / "by-seed.csv", macro)
    write(root / "macro.csv", aggregate(macro, ["warmup", "policy"], fields))
    print("Authorized changes", sum(int(r["run_checks"]) for r in totals))
    sources = [*Path("src").rglob("*.py"), *Path("configs").glob("*.yaml"),
               *Path("traces/alibaba").glob("MS_*.csv"), Path("experiments/ieee_access/metrics.py"),
               *Path("experiments").glob("temporal*.py"),
               *[Path("../alibaba-trace/src") / f for f in
                 ("train_temporal.py", "train_tcn.py", "train_ms150_rebound.py")]]
    for folder, name, paths in [(Path("."), "inputs", sources),
                                (root, "outputs", [*root.glob("*.csv"), *root.rglob("actions.csv"),
                                                   *root.rglob("*.pth"), *root.rglob("meta.json")])]:
        lines = [hashlib.sha256(p.read_bytes()).hexdigest() + "  " +
                 str(p.relative_to(folder)) for p in sorted(paths)]
        (root / f"{name}.sha256").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    torch.set_num_threads(1)
    output = Path(sys.argv[1]).resolve()
    forecast(output)
    report(output)
