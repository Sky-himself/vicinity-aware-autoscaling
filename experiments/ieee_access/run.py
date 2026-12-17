"""Reproduce the December 2026 draft in a new output directory."""
import argparse
import csv
from dataclasses import replace
import hashlib
import importlib.metadata
import json
import math
import os
from pathlib import Path
import platform
import subprocess
import sys
from unittest.mock import patch

import torch
import yaml
from hierarchical_edge_sim.env.api import Env
from hierarchical_edge_sim.autoscaler.common.load import load_autoscaler_from_yaml
from metrics import records, calc

HERE = Path(__file__).resolve().parent
REF = HERE / "reference"
ROOT = HERE.parents[1]
CONFIGS = [*range(16,20), *range(22,31), *range(33,55)]


def read(path):
    with path.open(encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def write(path, rows):
    with path.open("x", newline="") as stream:
        writer = csv.DictWriter(stream, list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def capture(out):
    inputs = [Path("../alibaba-trace/data/final_normalized_dataset.csv")]
    for folder, pattern in [("src","*.py"),("configs","*.yaml"),("models","*"),
                            ("traces","*.csv"),("../alibaba-trace/src","*.py"),
                            ("experiments/ieee_access","*")]:
        inputs.extend(p for p in Path(folder).rglob(pattern)
                      if p.is_file() and "__pycache__" not in p.parts)
    versions = {p: importlib.metadata.version(p) for p in
                ("numpy", "torch", "pyyaml", "matplotlib")}
    meta = dict(python=sys.version, platform=platform.platform(), packages=versions,
                torch_threads=torch.get_num_threads(), seed=42,
                sha256={str(p):digest(p) for p in sorted(inputs)})
    for repo in (".","../alibaba-trace"):
        if Path(repo,".git").exists():
            meta[repo] = subprocess.check_output(
                ["git","-C",repo,"rev-parse","HEAD"],text=True).strip()
    (out/"inputs.json").write_text(json.dumps(meta,indent=2))


def simulate(out):
    reference = read(REF/"verify.csv")
    assert [int(r["config"]) for r in reference] == CONFIGS
    results, auth, curve = [], [], []
    keys = list(read(REF/"metrics.csv")[0])[6:]
    original = Env._authorized_for_server
    for row in reference:
        i = int(row["config"])
        print("Replaying", i, flush=True)
        [cfg] = Path("configs").glob(f"{i}-*.yaml")
        env = Env.from_config(cfg)
        check = {"config":i,"checks":0,"denied":0}
        def authorized(self, actor_cluster_id, server_id, ms_id):
            decision = original(self, actor_cluster_id, server_id, ms_id)
            assert decision == (actor_cluster_id == self.world.servers[server_id].cluster_id)
            check["checks"] += 1
            check["denied"] += int(not decision)
            return decision
        sim = env.world_spec.sim
        assert sim.seed == 42
        campaign = int(Path(sim.results_dir).parent.name[:2])
        assert Path(sim.results_dir).name == row["comparison"]
        target = out/"runs"/str(i)
        env.world_spec = replace(env.world_spec,sim=replace(sim,results_dir=str(out/"staging")))
        with patch.object(Env,"_authorized_for_server",authorized):
            fresh = env.run(autoscaler=load_autoscaler_from_yaml(cfg))
        fresh.rename(target)
        auth.append(check)
        data = list(records(target))
        hi = 400 if i<26 else 721
        assert env.traces.horizon == hi
        selections = [(int(row["start"]),None)]
        if i>=33:
            selections.append((622,None))
            selections.extend((61,svc) for svc in sorted(env.list_microservices()))
        for lo,svc in selections:
            values = calc(data,lo,hi,svc,campaign==12 and bool(svc))
            results.append(dict(campaign=campaign,variant=row["comparison"],
                                reference_run=row["id"],service=svc or "all",
                                start=lo,end=hi,**dict(zip(keys,values,strict=True))))
        if i in (34,37):
            for t in range(70,92):
                rr = [r for r in data if r[0]==t and r[1]=="ms588"]
                curve.append(dict(config=i,t=t,demand=sum(r[5] for r in rr),
                                  capacity=sum(min((r[3]-.5)/.0004,(r[4]-256)/.02) for r in rr),
                                  cores=sum(r[3] for r in rr),replicas=len(rr),
                                  drops=sum(r[7] for r in rr)))
    write(out/"metrics.csv",results)
    write(out/"authorization.csv",auth)
    write(out/"burst.csv",curve)


def compare(out):
    differences = []
    for name in ("metrics","constraints","forecast","replay","gate"):
        expected = read(REF/(name+".csv"))
        actual = read(out/(name+".csv"))
        def key(r):
            return tuple(r.get(k,"") for k in ("config","campaign","variant","service",
                                               "predictor","target","threshold","start"))
        assert len(expected)==len(actual)
        for a,b in zip(sorted(expected,key=key),sorted(actual,key=key),strict=True):
            for k,v in a.items():
                w = b["reference_run" if k=="run" else k]
                if w==v:
                    continue
                try:
                    if math.isclose(float(v),float(w),abs_tol=1e-6,rel_tol=0):
                        continue
                except ValueError:
                    pass
                differences.append([name,key(a),k,v,w])
    (out/"differences.json").write_text(json.dumps(differences,indent=2))
    return differences


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--strict",action="store_true",help="also fail on known design violations")
    args = parser.parse_args()
    if not __debug__:
        raise SystemExit("Assertions required. Remove -O or PYTHONOPTIMIZE.")
    out = args.output.resolve()
    os.chdir(ROOT)
    out.mkdir(parents=True,exist_ok=False)
    (out/"runs").mkdir()
    torch.set_num_threads(1)
    capture(out)
    simulate(out)
    for step in ("constraints","forecast","replay","gate"):
        print(step, flush=True)
        with (out/(step+".csv")).open("x") as f:
            subprocess.run([sys.executable,"-B",str(HERE/(step+".py")),str(out/"runs")],
                           stdout=f,check=True)
    differences = compare(out)
    subprocess.run([sys.executable,"-B",str(HERE/"publish.py"),str(out)],check=True)
    design = read(out/"constraints.csv")
    missing = sum(int(r["states_without_home"]) for r in design)
    rejected = sum(int(s.split("=")[1]) for r in design for s in r["rejected_actions"].split())
    other = sum(int(r[k]) for r in design for k in r if k.endswith("_errors"))
    denied = sum(int(r["denied"]) for r in read(out/"authorization.csv"))
    mismatches = sum(r["match"]!="True" for r in read(out/"cells.csv"))
    summary = dict(configurations=len(design),baseline_differences=len(differences),
                   draft_cell_mismatches=mismatches,remote_only=missing,rejected=rejected,
                   other_constraint_errors=other,denied_writes=denied,
                   design_pass=not (missing or rejected or other or denied))
    (out/"summary.json").write_text(json.dumps(summary,indent=2))
    print(json.dumps(summary,indent=2))
    if differences or mismatches or other or denied:
        return 1
    return 2 if args.strict and not summary["design_pass"] else 0


if __name__=="__main__":
    sys.exit(main())
