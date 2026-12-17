"""Temporal evaluation from the simulator root. Each job owns one output directory."""
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path
from unittest.mock import patch

import torch
import yaml
from hierarchical_edge_sim.env.api import Env
from hierarchical_edge_sim.autoscaler.common.load import load_autoscaler_from_yaml
from hierarchical_edge_sim.autoscaler.proactive_auto_scaler.predictors.tcn import TcnDeltaPredictor
from ieee_access.metrics import records, calc

SCENARIOS = {"shared": 33, "split": 50, "four": 38, "eight": 43}
SEEDS = (42, 43, 44)
SERVICES = (133, 150, 205, 215, 460, 588, 693, 859)


def write(path, rows):
    with path.open("x", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def series(ms):
    with Path(f"traces/alibaba/MS_{ms}.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert [int(r["time_unit"]) for r in rows] == list(range(1, 722))
    return [int(r["requests"]) for r in rows]


class Hourly:
    def predict_horizon(self, history_rps, **kwargs):
        return history_rps[:5]


def check(run, cfg, offset, checks):
    caps = {s["id"]: (c["id"], s) for c in cfg["topology"]["clusters"] for s in c["servers"]}
    allowed = {k: v["members"] for v in cfg["topology"]["vicinities"] for k in v["members"]}
    services = {m["id"]: m for a in cfg["apps"] for m in a["microservices"]}
    home = {k: caps[m["containers"][0]["server_id"]][0] for k, m in services.items()}
    live = set()
    use = defaultdict(complex)
    for f in run.glob("apps/*/*/*.log.csv"):
        b = json.loads(f.with_name(f.name.replace(".log.csv", ".meta.json")).read_text())
        sid, ms = b["server_id"], b["microservice_id"]
        cluster, cap = caps[sid]
        assert cluster == b["cluster_id"] and cluster in allowed[home[ms]]
        with f.open() as stream:
            for x in csv.DictReader(stream):
                t = int(x["time_unit"])
                cpu, ram = float(x["cpu_core_capacity"]), float(x["ram_size_capacity_mb"])
                assert b["cpu_min_cores"] <= cpu <= b["cpu_max_cores"]
                assert b["ram_min_mb"] <= ram <= b["ram_max_mb"]
                use[t, sid] += complex(cpu, ram)
                assert use[t, sid].real <= cap["cpu_cap_cores"] + 1e-6
                assert use[t, sid].imag <= cap["ram_cap_mb"] + 1e-6
                if cluster == home[ms]:
                    live.add((ms, t))
    rows = list(records(run))
    offered = defaultdict(float)
    for t, ms, _, _, _, a, *_ in rows:
        offered[ms, t] += a
    for ms in services:
        for t, demand in enumerate(series(ms[2:])[offset:], 1):
            assert (ms, t) in live and abs(offered[ms, t] - demand) < 1e-4
    seen = set()
    with (run / "actions.csv").open() as f:
        for act in csv.DictReader(f):
            if act["action_type"] in ("spawn", "terminate", "resize"):
                key = act["tau"], act["container_id"]
                assert act["result_code"] == "OK" and key not in seen
                if act["reason"] != "seed":
                    seen.add(key)
            else:
                assert act["result_code"] == "LOGGED"
    assert len(seen) == len(checks)
    return rows


def replay(root, job, warm):
    folder = root / f"{job}-{warm}"
    folder.mkdir()
    offset = 621 - warm
    for ms in SERVICES:
        write(folder / f"MS_{ms}.csv", [dict(time_unit=i, requests=n)
              for i, n in enumerate(series(ms)[offset:], 1)])
    scores = []
    policies = [("tcn", 4)] if job.isdigit() else [
        ("reactive", 0), ("persistence", 1), ("hourly", 1), ("hpa", 2), ("proscale", 3)]
    for scenario, start in SCENARIOS.items():
        for policy, shift in policies:
            # The four-service campaign has TCN before HPA and ProScale.
            config = start + ({2: 3, 3: 4, 4: 2}.get(shift, shift) if start == 38 else shift)
            cfg = yaml.safe_load(next(Path("configs").glob(f"{config}-*.yaml")).read_text())
            label = "persistence" if policy == "hourly" else policy
            assert Path(cfg["sim"]["results_dir"]).name == f"vicinity_{label}"
            cfg["traces_dir"] = str(folder)
            cfg["sim"]["results_dir"] = str(folder / scenario / policy)
            assert cfg["sim"]["seed"] == 42
            if policy in ("hourly", "persistence", "tcn"):
                params = cfg["autoscaler"]["params"]
                params["time_tick_offset"] = offset
                if policy == "tcn":
                    models = root / "models" / job
                    params["model_dir"] = str(models / "ms588")
                    params["model_dirs"] = {f"ms{ms}": str(models / f"ms{ms}") for ms in SERVICES}
            path = folder / f"{scenario}-{policy}.yaml"
            path.write_text(yaml.safe_dump(cfg))
            env = Env.from_config(path)
            controller = load_autoscaler_from_yaml(path)
            if policy == "hourly":
                controller._sensing.predictor = Hourly()
            checks = []
            original = Env._authorized_for_server

            def authorize(self, actor_cluster_id, server_id, ms_id):
                ok = original(self, actor_cluster_id, server_id, ms_id)
                assert ok and actor_cluster_id == self.world.servers[server_id].cluster_id
                checks.append(ok)
                return ok

            with patch.object(Env, "_authorized_for_server", authorize):
                run = env.run(autoscaler=controller)
            rows = check(run, cfg, offset, checks)
            for svc in ["all", *sorted(env.list_microservices())]:
                q, drops, loss, miss, cpu, ram, delay = calc(
                    rows, warm+1, warm+100, None if svc == "all" else svc)[:7]
                scores.append(dict(scenario=scenario, config=config, policy=policy, seed=job,
                                   warmup=warm, service=svc, offered=q, drops=drops, drop_pct=loss,
                                   miss_pct=miss, cores=cpu, MB=ram, mean_ms=delay,
                                   run_checks=len(checks) if svc == "all" else ""))
            print(job, warm, scenario, policy, flush=True)
    write(folder / "scores.csv", scores)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    torch.set_num_threads(1)
    replay(Path(sys.argv[1]).resolve(), sys.argv[2], int(sys.argv[3]))
