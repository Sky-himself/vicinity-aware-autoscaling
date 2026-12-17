"""Phase 4 factorial controls and rolling replays, from HierarchicalEdgeSim."""
import argparse
import csv
import json
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack
from dataclasses import replace
from functools import lru_cache
from itertools import islice
from pathlib import Path
from statistics import mean
from unittest.mock import patch

import torch
import yaml
import temporal
from phase3b.run import (METHODS, SCENARIOS, SEEDS, SERVICES, Env, MicroserviceModelMap,
                          calc, check, load_autoscaler_from_yaml, local_only, predictor,
                          proactive, reactive, read, series, write)

STARTS = (422, 522, 622)
ARMS = [(m, "baseline") for m in ("reactive", "persistence", "hourly")] + [
    (m, str(seed)) for seed in SEEDS for m in ("tcn", "selected")]
MODES = ("vicinity", "local", "pool", "cpu4", "cpu6", "ms1", "ms25", "ms50")
SWEEPS = ("target40", "target50", "target70", "target79", "gate0", "gate25", "gate75", "gate100")


def variants(start, method):
    if start != 622:
        return MODES[:2]
    return MODES + (() if method == "reactive" else SWEEPS)


def development(n, start):
    with Path(f"traces/alibaba/MS_{n}.csv").open() as f:
        data = list(islice(csv.DictReader(f), start-1))
    assert [int(r["time_unit"]) for r in data] == list(range(1, start))
    return [int(r["requests"]) for r in data]


def models(root, start):
    return Path("results/phase3/models").resolve() if start == 622 else root / "models" / str(start)


def select(root, start):
    torch.set_num_threads(1)
    folder = root / str(start)
    folder.mkdir(exist_ok=True)
    scores = []
    for n in SERVICES:
        y = development(n, start)
        ms = f"ms{n}"
        for seed in SEEDS:
            values = {}
            for m in METHODS:
                p = predictor(models(root, start), seed, ms, m)
                if m == "tcn":
                    assert p.meta["train"].get("test_start", 622) == start
                    assert (p.load_min, p.load_max) == (min(y[:-98]), max(y[:-98]))
                errors = []
                for t in range(start-99, start-5):
                    hist = y[t-60:t]
                    hat = p.predict_horizon([x/60 for x in hist], counts=hist, time_ticks=list(range(t-60, t)))
                    errors.append(abs(max(hat)*60 - max(y[t:t+5])))
                assert len(errors) == 94
                values[m] = mean(errors)
            scores.append(dict(service=ms, seed=seed, **values, selected=min(METHODS, key=values.get)))
    write(folder / "selection.csv", scores)
    if start == 622:
        assert read(folder / "selection.csv") == read(Path("results/phase3b/selection.csv"))
    for n in SERVICES:
        trace = series(n)[start-61:start+99]
        assert len(trace) == 160
        write(folder / f"MS_{n}.csv", [dict(time_unit=t, requests=v) for t, v in enumerate(trace, 1)])


def topology(cfg, mode, scenario):
    top = cfg["topology"]
    clusters = top["clusters"]
    workers = [s for c in clusters for s in c["servers"]]
    if mode == "pool":
        # Retain all seed server IDs and every worker. Split owners receive
        # two formerly shared workers apiece, in original worker order.
        if scenario == "split":
            assert [len(c["servers"]) for c in clusters] == [1, 1, 4]
            for i in range(2):
                clusters[i]["servers"].extend(clusters[2]["servers"][2*i:2*i+2])
            top["clusters"] = clusters[:2]
            top["latency_ms"] = [e for e in top["latency_ms"] if "c3" not in (e["from"], e["to"])]
        else:
            top["clusters"] = [dict(id="c1", servers=workers)]
            top.pop("latency_ms")
        top["vicinities"][0]["members"] = [c["id"] for c in top["clusters"]]
        top["vicinities"][0]["leader"] = "c1"
        assert len(workers) == sum(len(c["servers"]) for c in top["clusters"])
    if mode.startswith("cpu"):
        for s in workers:
            s["cpu_cap_cores"] = float(mode[3:])
    if mode.startswith("ms"):
        for link in top["latency_ms"]:
            link["ms"] = float(mode[2:])
    return sum(s["cpu_cap_cores"] for s in workers)


@lru_cache(None)
def backend(folder, seed, ms, method):
    return predictor(folder, seed, ms, method)


def simulate(args):
    torch.set_num_threads(1)
    root, start, scenario, method, seed, mode = args
    folder = root / str(start)
    dest = folder / scenario / f"{method}-{seed}" / mode
    if (dest / "scores.csv").is_file():
        return
    dest.mkdir(parents=True, exist_ok=True)
    auto = method != "reactive"
    i = SCENARIOS[scenario] + int(auto)
    cfg = yaml.safe_load(next(Path("configs").glob(f"{i}-*.yaml")).read_text())
    assert cfg["sim"]["seed"] == 42
    assert Path(cfg["sim"]["results_dir"]).name == ("vicinity_persistence" if auto else "vicinity_reactive")
    cap = topology(cfg, mode, scenario)
    cfg["sim"]["results_dir"] = str(dest)
    cfg["traces_dir"] = str(folder)
    if auto:
        params = cfg["autoscaler"]["params"]
        params["time_tick_offset"] = start-61
        if mode.startswith("target"):
            params["theta_target"] = int(mode[6:])/100
    file = dest / "config.yaml"
    file.write_text(yaml.safe_dump(cfg))
    env = Env.from_config(file)
    ctrl = load_autoscaler_from_yaml(file)
    home = {ms: env.get_app_owner_cluster_id(ms) for ms in env.list_microservices()}
    if auto:
        choices = {r["service"]: r["selected"] for r in read(folder / "selection.csv") if r["seed"] == seed}
        if mode.startswith("gate"):
            ctrl.params = replace(ctrl.params, kappa_min=int(mode[4:])/100)
            ctrl._sensing.params = ctrl.params
        assert ctrl.params.theta_target == (int(mode[6:])/100 if mode.startswith("target") else .6)
        ctrl._sensing.predictor = MicroserviceModelMap(None, {
            ms: backend(models(root, start), seed, ms, choices[ms] if method == "selected" else method)
            for ms in home})
    checks = []
    original = Env._authorized_for_server
    local = mode in ("pool", "local")

    def authorize(self, actor_cluster_id, server_id, ms_id):
        ok = original(self, actor_cluster_id, server_id, ms_id)
        assert ok and actor_cluster_id == self.world.servers[server_id].cluster_id
        assert not local or actor_cluster_id == home[ms_id]
        checks.append(ok)
        return ok

    with ExitStack() as stack:
        stack.enter_context(patch.object(Env, "_authorized_for_server", authorize))
        if local:
            stack.enter_context(patch.object(proactive if auto else reactive, "resolve_help", local_only))
        run = env.run(autoscaler=ctrl)
    # The Phase 3 checker expects a trace ending at the end of the run.
    with patch.object(temporal, "series", lambda ms: series(ms)[:start+99]):
        rows = check(run, cfg, start-61, checks)
    assert max(r[0] for r in rows) == 160
    if local:
        assert all(k == home[ms] for _, ms, k, *_ in rows)
    totals = defaultdict(float)
    for t, ms, k, cpu, *_ in rows:
        if t > 60:
            totals[t] += cpu
    assert len(totals) == 100 and max(totals.values()) <= cap+1e-6
    scores = []
    for svc in ["all", *sorted(home)]:
        q, drops, loss, miss, cpu, ram, delay = calc(rows, 61, 160, None if svc == "all" else svc)[:7]
        scores.append(dict(start=start, scenario=scenario, policy=method, seed=seed, mode=mode,
                           service=svc, offered=q, drops=drops, drop_pct=loss, miss_pct=miss,
                           cores=cpu, MB=ram, mean_ms=delay, budget=cap,
                           peak_cores=max(totals.values()) if svc=="all" else "",
                           checks=len(checks) if svc=="all" else ""))
    write(dest / "scores.csv", scores)


def tasks(root, start):
    return [(root, start, scenario, m, seed, mode) for mode in MODES+SWEEPS
            for scenario in SCENARIOS for m, seed in ARMS if mode in variants(start, m)]


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("start", type=int, choices=STARTS)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    root = args.root.resolve()
    if not (root / str(args.start) / "MS_859.csv").exists():
        select(root, args.start)
    jobs = tasks(root, args.start)
    with ProcessPoolExecutor(args.workers) as pool:
        for n, _ in enumerate(pool.map(simulate, jobs), 1):
            if n%36 == 0 or n == len(jobs):
                print(args.start, n, len(jobs), flush=True)
