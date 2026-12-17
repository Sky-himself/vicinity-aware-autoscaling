"""Diagnostic only. Hold the trained TCN and ladder fixed, varying gate threshold."""
from pathlib import Path
from tempfile import TemporaryDirectory
from dataclasses import replace
import torch,csv
from metrics import records,calc
from hierarchical_edge_sim.env.api import Env
from hierarchical_edge_sim.autoscaler.common.load import load_autoscaler_from_yaml
torch.set_num_threads(1)
print('config,threshold,start,drop_pct,miss_pct,cores,ms215_drop_pct,accepted_mutations,ms215_mutations')
for config in (37,40,47,54):
    path=next(Path('configs').glob(f'{config}-*.yaml'))
    for k in (0,.5):
        policy=load_autoscaler_from_yaml(path)
        policy.params=replace(policy.params,kappa_min=k)
        policy._sensing.params=policy.params
        env=Env.from_config(path)
        with TemporaryDirectory() as tmp:
            env.world_spec=replace(env.world_spec,sim=replace(env.world_spec.sim,results_dir=tmp))
            run=env.run(autoscaler=policy)
            rows=list(records(run))
            actions=list(csv.DictReader(open(run/'actions.csv')))
        for lo in (61,622):
            v=calc(rows,lo,721)
            ok=[x for x in actions if lo-1<=int(x['tau'])<721 and x['result_code']=='OK' and x['action_type'] in ('spawn','resize','terminate')]
            print(config,k,lo,*v[2:5],calc(rows,lo,721,'ms215')[2] if config in (40,47) else '',len(ok),sum(x['ms_id']=='ms215' for x in ok),sep=',',flush=True)
