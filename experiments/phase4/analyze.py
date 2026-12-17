"""Validate experiment coverage and calculate prespecified comparisons."""
from collections import defaultdict
from itertools import combinations
from pathlib import Path
from statistics import mean
import csv
import hashlib
import sys

from run import SCENARIOS, SEEDS, STARTS, tasks, read

FIELDS = ["drop_pct", "miss_pct", "cores", "MB", "mean_ms", "peak_cores"]
POLICIES = ["persistence", "hourly", "tcn", "selected"]
GRID = [40, 50, 60, 70, 79]


def save(path, rows):
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def group(rows, keys, fields=FIELDS):
    groups = defaultdict(list)
    for r in rows:
        groups[tuple(r[k] for k in keys)].append(r)
    return [dict(zip(keys, key), **{f: mean(float(r[f]) for r in batch) for f in fields})
            for key, batch in groups.items()]


def closest(a, b):
    def priority(pair):
        i, j = pair
        x, y = float(a[i]["cores"]), float(b[j]["cores"])
        return (200*abs(x-y)/(x+y), abs(i-60)+abs(j-60), i, j)
    gap, _, i, j = min(priority((i, j)) for i in a for j in b)
    return gap, i, j


def matches(totals):
    arms = defaultdict(dict)
    for r in totals:
        m = r["mode"]
        if r["start"] != "622" or r["policy"] not in POLICIES:
            continue
        if m == "vicinity" or m.startswith("target"):
            arms[r["scenario"], r["policy"], r["seed"]][60 if m=="vicinity" else int(m[6:])] = r
    assert all(sorted(batch)==GRID for batch in arms.values())
    pairs = []
    for left, right in combinations(POLICIES, 2):
        for scenario in SCENARIOS:
            for seed in (SEEDS if right in ("tcn", "selected") else ["baseline"]):
                a, b = [arms[scenario, p, str(seed) if p in ("tcn", "selected") else "baseline"]
                        for p in (left, right)]
                gap, i, j = closest(a, b)
                row = dict(left=left, right=right, scenario=scenario, seed=seed,
                           left_target=i/100, right_target=j/100, gap_pct=gap,
                           matched=int(gap<=2))
                for f in FIELDS:
                    row["left_"+f] = a[i][f]
                    row["right_"+f] = b[j][f]
                    row["delta_"+f] = float(b[j][f])-float(a[i][f])
                pairs.append(row)
    assert len(pairs)==64
    summary = []
    for left, right in combinations(POLICIES, 2):
        full = [r for r in pairs if (r["left"], r["right"]) == (left, right)]
        good = [r for r in full if r["matched"]]
        # Give each represented scenario equal weight, including when only
        # a subset of its seeds has a near-CPU match.
        fields = ["gap_pct"] + [s+"_"+f for f in FIELDS for s in ("left","right","delta")]
        by_scenario = group(good, ["scenario"], fields)
        summary.append(dict(left=left, right=right, attempted=len(full), matched=len(good),
                            scenarios=len(by_scenario), right_wins=sum(r["delta_drop_pct"] < -1e-7 for r in good),
                            ties=sum(abs(r["delta_drop_pct"]) <= 1e-7 for r in good),
                            **{k:mean(r[k] for r in by_scenario) if good else "" for k in fields}))
    return pairs, summary


def analyze(root):
    records, fits, choices = [], [], []
    for start in STARTS:
        for row in read(root / str(start) / "selection.csv"):
            choices.append(dict(start=start, **row))
            folder = Path("results/phase3/models") if start == 622 else root/"models"/str(start)
            import json
            meta = json.loads((folder/row["seed"]/row["service"]/"meta.json").read_text())
            tr = meta["train"]
            assert tr["score"] <= min(x[1] for x in tr["history"]) + 1e-6
            fits.append(dict(start=start, service=row["service"], seed=row["seed"],
                             train_end=start-99, low=meta["load_min"], high=meta["load_max"],
                             chosen_epoch=tr["chosen_epoch"], epochs=len(tr["history"]), score=tr["score"]))
        for _, _, scenario, method, seed, mode in tasks(root, start):
            path = root/str(start)/scenario/f"{method}-{seed}"/mode
            rows = read(path/"scores.csv")
            assert rows[0]["service"]=="all"
            assert all([r[k] for k in ("start","scenario","policy","seed","mode")] ==
                       [str(start),scenario,method,seed,mode] for r in rows)
            assert len(rows) == dict(shared=3,split=3,four=5,eight=9)[scenario]
            assert sum(int(r["offered"]) for r in rows[1:]) == int(rows[0]["offered"])
            records.extend(rows)
    assert len(choices)==72
    totals = [r for r in records if r["service"]=="all"]
    assert len(totals)==688
    for start in STARTS:
        for s in SCENARIOS:
            assert len({r["offered"] for r in totals if r["start"]==str(start) and r["scenario"]==s})==1
    def key(r):
        return tuple(r[k] for k in ("scenario","policy","seed","service","mode"))
    ref = {key(r):r for r in read(Path("results/phase3b/scores.csv")) if r["warmup"]=="60"}
    compared = 0
    for r in records:
        if r["start"]!="622" or r["mode"] not in ("vicinity","local","gate0"):
            continue
        k = key(r)
        if k[-1]=="gate0":
            k = k[:-1]+("open",)
            if k not in ref:
                continue
        for field in FIELDS[:-1]+["offered","drops"]:
            assert abs(float(r[field])-float(ref[k][field]))<1e-7, (k,field)
        compared += 1
    assert compared == len(ref)
    print("Phase 3B rows verified", compared, "runs",len(totals),
          "mutations", sum(int(r["checks"]) for r in totals))
    save(root/"scores.csv", records)
    save(root/"choices.csv", choices)
    save(root/"fits.csv", fits)
    for name, keys in [("macro",[]),("scenarios",["scenario"]),("seeds",["seed"])]:
        save(root/(name+".csv"), group(totals, ["start","mode","policy"]+keys))
    main = [r for r in totals if r["mode"] in ("local","vicinity")]
    save(root/"period-means.csv", group(main, ["mode","policy"]))
    pairs, summary = matches(totals)
    save(root/"matched.csv", pairs)
    save(root/"matched-summary.csv", summary)
    files = sorted(root.glob("*.csv"))
    (root/"numerical.sha256").write_text("".join(
        hashlib.sha256(f.read_bytes()).hexdigest()+"  "+f.name+"\n" for f in files))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    analyze(Path(sys.argv[1]))
