"""Phase 3B. Run from the simulator root with experiments on PYTHONPATH."""
import csv
import json
import sys
from contextlib import ExitStack
from dataclasses import replace
from itertools import islice
from pathlib import Path
from statistics import mean
from unittest.mock import patch

import torch
import yaml
from temporal import (SCENARIOS, SERVICES, SEEDS, Hourly, TcnDeltaPredictor, Env,
                      calc, check, load_autoscaler_from_yaml, series, write)
from hierarchical_edge_sim.autoscaler.proactive_auto_scaler import policy as proactive
from hierarchical_edge_sim.autoscaler.reactive_local import policy as reactive
from hierarchical_edge_sim.autoscaler.reactive_local.vicinity import leftover_to_unmet_demand
from hierarchical_edge_sim.autoscaler.proactive_auto_scaler.predictors.persistence import PersistencePredictor
from hierarchical_edge_sim.autoscaler.proactive_auto_scaler.predictors.model_map import MicroserviceModelMap
from hierarchical_edge_sim.autoscaler.proactive_auto_scaler.sensing import ProactiveSensing

METHODS = ("persistence", "hourly", "tcn")


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def predictor(models, seed, ms, method):
    if method == "hourly":
        return Hourly()
    if method == "persistence":
        return PersistencePredictor(5)
    assert method == "tcn"
    obj = TcnDeltaPredictor.from_model_dir(models / str(seed) / ms)
    assert obj.meta["msname"].lower().replace("_", "") == ms
    assert obj.meta["train"]["seed"] == int(seed)
    return obj


def peak_score(obj, y):
    assert len(y) == 621
    errors = []
    for t in range(523, 617):
        history = y[t-60:t]
        pred = obj.predict_horizon([x/60 for x in history], counts=history,
                                   time_ticks=list(range(t-60, t)))
        assert len(pred) == 5
        errors.append(abs(max(pred)*60 - max(y[t:t+5])))
    return mean(errors)


def select(models, root):
    root.mkdir()
    rows = []
    for n in SERVICES:
        ms = f"ms{n}"
        with Path(f"traces/alibaba/MS_{n}.csv").open() as f:
            prefix = list(islice(csv.DictReader(f), 621))
        assert [int(x["time_unit"]) for x in prefix] == list(range(1, 622))
        y = [int(x["requests"]) for x in prefix]
        for seed in SEEDS:
            scores = {m: peak_score(predictor(models, seed, ms, m), y) for m in METHODS}
            rows.append(dict(service=ms, seed=seed, **scores, selected=min(METHODS, key=scores.get)))
    write(root / "selection.csv", rows)


def local_only(env, help_q, pending, tau, releases=None):
    return [leftover_to_unmet_demand(req) for req in help_q]


def jobs(seed, warm):
    methods = ("reactive", "persistence", "hourly") if seed == "baseline" else ("tcn", "selected")
    for method in methods:
        for mode in ("local", "vicinity"):
            yield method, mode
        if warm and method in ("hourly", "tcn"):
            yield method, "open"


def run(models, root, seed, warm, swaps=False):
    choices = {r["service"]: r["selected"] for r in read(root / "selection.csv") if r["seed"] == seed}
    folder = root / (f"swap-{seed}" if swaps else f"{seed}-{warm}")
    folder.mkdir()
    offset = 621 - warm
    for n in SERVICES:
        write(folder / f"MS_{n}.csv", [dict(time_unit=t, requests=v)
              for t, v in enumerate(series(n)[offset:], 1)])
    results, gate = [], []
    for scenario, start in SCENARIOS.items():
        variants = [("hourly588", "vicinity"), ("tcn150", "vicinity")] if swaps else jobs(seed, warm)
        for method, mode in variants:
            auto = method != "reactive"
            config = start + int(auto)
            cfg = yaml.safe_load(next(Path("configs").glob(f"{config}-*.yaml")).read_text())
            assert cfg["sim"]["seed"] == 42
            assert Path(cfg["sim"]["results_dir"]).name == ("vicinity_persistence" if auto else "vicinity_reactive")
            path = folder / scenario / method / mode
            path.mkdir(parents=True)
            cfg["sim"]["results_dir"] = str(path)
            cfg["traces_dir"] = str(folder)
            if auto:
                cfg["autoscaler"]["params"]["time_tick_offset"] = offset
            file = path / "config.yaml"
            file.write_text(yaml.safe_dump(cfg))
            env = Env.from_config(file)
            ctrl = load_autoscaler_from_yaml(file)
            home = {ms: env.get_app_owner_cluster_id(ms) for ms in env.list_microservices()}
            if auto:
                assert ctrl.params.forecast_horizon == 5 and ctrl.params.feature_window == 60
                mapping = {ms: choices[ms] if method == "selected" else method for ms in home}
                if method == "hourly588":
                    mapping = {ms: "hourly" if ms == "ms588" else "tcn" for ms in home}
                elif method == "tcn150":
                    mapping = {ms: "tcn" if ms == "ms150" else "hourly" for ms in home}
                assert ctrl.params.kappa_min == .5
                if mode == "open":
                    ctrl.params = replace(ctrl.params, kappa_min=0.)
                    ctrl._sensing.params = ctrl.params
                ctrl._sensing.predictor = MicroserviceModelMap(None, {
                    ms: predictor(models, seed, ms, m) for ms, m in mapping.items()})
            key = dict(scenario=scenario, seed=seed, warmup=warm, policy=method, mode=mode)
            auth = Env._authorized_for_server
            sense = ProactiveSensing.on_tick
            checks = []

            def authorize(self, actor_cluster_id, server_id, ms_id):
                ok = auth(self, actor_cluster_id, server_id, ms_id)
                assert ok and actor_cluster_id == self.world.servers[server_id].cluster_id
                if mode == "local":
                    assert actor_cluster_id == home[ms_id]
                checks.append(ok)
                return ok

            def observe(self, env, tau):
                recs = sense(self, env, tau)
                if warm <= tau < warm+100:
                    for rec in recs:
                        if rec.history_full:
                            gate.append(dict(**key, service=rec.ms_id, origin=offset+tau,
                                             kappa=rec.kappa, trusted=int(rec.kappa >= ctrl.params.kappa_min),
                                             peak=max(rec.forecast_rps)*60))
                return recs

            with ExitStack() as stack:
                stack.enter_context(patch.object(Env, "_authorized_for_server", authorize))
                if mode == "local":
                    stack.enter_context(patch.object(proactive if auto else reactive, "resolve_help", local_only))
                if auto:
                    stack.enter_context(patch.object(ProactiveSensing, "on_tick", observe))
                logs = env.run(autoscaler=ctrl)
            data = check(logs, cfg, offset, checks)
            if mode == "local":
                assert all(k == home[ms] for _, ms, k, *_ in data)
            for svc in ["all", *sorted(home)]:
                q, drops, loss, miss, cpu, ram, delay = calc(
                    data, warm+1, warm+100, None if svc == "all" else svc)[:7]
                remote = sum(c for t, ms, k, c, *_ in data
                             if t > warm and k != home[ms] and svc in ("all", ms))/100
                results.append(dict(**key, service=svc, offered=q, drops=drops, drop_pct=loss,
                                    miss_pct=miss, cores=cpu, MB=ram, mean_ms=delay,
                                    remote_cores=remote, checks=len(checks) if svc == "all" else ""))
        print(seed, warm, scenario, flush=True)
    write(folder / "scores.csv", results)
    write(folder / "gate.csv", gate)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    torch.set_num_threads(1)
    models = Path(sys.argv[1]).resolve() / "models"
    root = Path(sys.argv[2]).resolve()
    if len(sys.argv) == 3:
        select(models, root)
    else:
        run(models, root, sys.argv[3], int(sys.argv[4]), sys.argv[5:] == ["swap"])
