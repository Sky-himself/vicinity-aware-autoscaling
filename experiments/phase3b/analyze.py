"""Check Phase 3 controls and compute paired effects across scenarios and seeds."""
from collections import defaultdict
from pathlib import Path
from statistics import mean
import sys

from run import METHODS, SCENARIOS, SEEDS, jobs, read, series


def group(rows, keys, fields):
    groups = defaultdict(list)
    for r in rows:
        groups[tuple(r[k] for k in keys)].append(r)
    return [dict(zip(keys, k), **{f: mean(float(r[f]) for r in batch) for f in fields})
            for k, batch in groups.items()]


def analyze(base, out):
    def save(path, rows):
        # Generated tables can be rebuilt from the preserved run logs.
        with path.open("w", newline="") as f:
            import csv
            writer = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)

    data, gates = [], []
    for seed in ("baseline", *map(str, SEEDS)):
        for w in (60, 0):
            p = out / f"{seed}-{w}"
            scores = read(p / "scores.csv")
            assert [(r["scenario"], r["policy"], r["mode"]) for r in scores if r["service"] == "all"] == [
                (s, m, mode) for s in SCENARIOS for m, mode in jobs(seed, w)]
            assert all(r["seed"] == seed and int(r["warmup"]) == w for r in scores)
            data.extend(scores)
            gates.extend(read(p / "gate.csv"))
    fields = ["drop_pct", "miss_pct", "cores", "MB", "mean_ms", "remote_cores"]
    def key(r):
        return tuple(r[k] for k in ("warmup", "scenario", "policy", "seed", "service"))
    original = {key(r): r for r in read(base / "simulation.csv") if r["policy"] in (*METHODS, "reactive")}
    lookup = {(key(r), r["mode"]): r for r in data}
    assert len(lookup) == len(data)
    for k, r in original.items():
        new = lookup[k, "vicinity"]
        for f in ["offered", "drops", *fields[:-1]]:
            assert abs(float(new[f]) - float(r[f])) < 1e-7, (k, f, new[f], r[f])
    paired = []
    for r in data:
        if r["mode"] != "local":
            continue
        v = lookup[key(r), "vicinity"]
        assert r["offered"] == v["offered"] and float(r["remote_cores"]) == 0
        paired.append(dict(zip(("warmup", "scenario", "policy", "seed", "service"), key(r)),
                           drop_reduction_pp=float(r["drop_pct"])-float(v["drop_pct"]),
                           miss_reduction_pp=float(r["miss_pct"])-float(v["miss_pct"]),
                           extra_cores=float(v["cores"])-float(r["cores"]),
                           borrowed_cores=v["remote_cores"]))
    save(out / "scores.csv", data)
    save(out / "paired.csv", paired)
    totals = [r for r in data if r["service"] == "all"]
    assert len(totals) == 160
    print(len(original), "matched control rows,", sum(int(r["checks"]) for r in totals), "authorized mutations")
    keys = ["warmup", "mode", "policy"]
    save(out / "macro.csv", group(totals, keys, fields))
    save(out / "seeds.csv", group(totals, keys+["seed"], fields))
    save(out / "scenarios.csv", group(totals, keys+["scenario"], fields))
    save(out / "services.csv", group(data, keys+["scenario", "service"], fields+["drops", "offered"]))
    # Use one gate trace per service, avoiding double-counting repeated scenarios.
    traces = defaultdict(dict)
    for r in gates:
        if r["warmup"] != "60" or r["mode"] != "vicinity":
            continue
        k = (r["service"], r["policy"], r["seed"])
        t = int(r["origin"])
        if t in traces[k]:
            assert traces[k][t]["trusted"] == r["trusted"]
        traces[k][t] = r
    diagnostics = []
    for (ms, policy, seed), trace in sorted(traces.items()):
        assert sorted(trace) == list(range(621,721))
        y = series(ms[2:])
        signed, effective = [], []
        for t in range(621,717):
            peak = float(trace[t]["peak"])
            actual = max(y[t:t+5])
            signed.append(peak-actual)
            gated = max(y[t-1], peak) if int(trace[t]["trusted"]) else y[t-1]
            effective.append(gated-actual)
        diagnostics.append(dict(service=ms, policy=policy, seed=seed,
            trusted=sum(int(r["trusted"]) for r in trace.values()),
            peak_mae=mean(map(abs, signed)), peak_bias=mean(signed),
            sizing_shortfall=mean(max(-e,0) for e in effective),
            sizing_excess=mean(max(e,0) for e in effective)))
    assert len(diagnostics) == 64
    save(out / "gate-by-seed.csv", diagnostics)
    save(out / "diagnostics.csv", group(diagnostics, ["service", "policy"], list(diagnostics[0])[3:]))


    # Attribute each service's share of scenario-wide drops with the same
    # offered-demand denominator as the main comparison. Absent services add zero.
    services = read(out / "services.csv")
    demand = {(r["scenario"], r["policy"]): float(r["offered"]) for r in services
              if r["service"] == "all" and r["warmup"] == "60" and r["mode"] == "vicinity"}
    parts = defaultdict(float)
    for r in services:
        if r["warmup"] == "60" and r["mode"] == "vicinity" and r["service"] != "all":
            parts[r["service"], r["policy"]] += 25*float(r["drops"])/demand[r["scenario"], r["policy"]]
    contributions = [dict(service=ms, **{m: parts[ms, m] for m in ("hourly", "tcn", "selected")})
                     for ms in sorted({k[0] for k in parts})]
    for r in read(out / "macro.csv"):
        if r["warmup"] == "60" and r["mode"] == "vicinity" and r["policy"] in contributions[0]:
            assert abs(sum(x[r["policy"]] for x in contributions)-float(r["drop_pct"])) < 1e-6
    save(out / "contributions.csv", contributions)

    swaps = [r for seed in SEEDS for r in read(out / f"swap-{seed}" / "scores.csv")]
    swapped = [r for r in swaps if r["service"] == "all"]
    assert len(swapped) == 24
    save(out / "swaps.csv", swaps)
    save(out / "swap-means.csv", group(swapped, ["policy"], fields))
    print(sum(int(r["checks"]) for r in swapped), "authorized swap mutations")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    analyze(Path(sys.argv[1]), Path(sys.argv[2]))
