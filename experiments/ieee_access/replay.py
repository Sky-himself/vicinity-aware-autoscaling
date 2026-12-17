"""Replay alternative predictors with the same controller, using temporary logs."""
from metrics import records,calc
from hierarchical_edge_sim.env.api import Env
from hierarchical_edge_sim.autoscaler.common.load import load_autoscaler_from_yaml
from pathlib import Path
from dataclasses import replace
from tempfile import TemporaryDirectory
class Hourly:
    def predict_horizon(self,history_rps,**kw):
        return history_rps[:5]
print('config,predictor,target,start,drop_pct,miss_pct,cores,ms215_drop_pct')
for config in [34,51,39,44]:
    path=next(Path('configs').glob(f'{config}-*.yaml'))
    for target in ([None]+([i/1000 for i in range(325,601,25)] if config==34 else [])):
        policy=load_autoscaler_from_yaml(path)
        if target is None:
            policy._sensing.predictor=Hourly()
        else:
            policy.params=replace(policy.params,theta_target=target)
            policy._sensing.params=policy.params
        env=Env.from_config(path)
        with TemporaryDirectory() as tmp:
            env.world_spec=replace(env.world_spec,sim=replace(env.world_spec.sim,results_dir=tmp))
            rows=list(records(env.run(autoscaler=policy)))
        for lo in (61,622):
            v=calc(rows,lo,721)
            print(config,'hourly' if target is None else 'persistence',target or .60,lo,*v[2:5],calc(rows,lo,721,'ms215')[2] if config in (39,44) else '',sep=',',flush=True)
