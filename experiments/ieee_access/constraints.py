"""Check logged serving states and unsuccessful actions in every evaluated configuration."""
from pathlib import Path
import json,csv,yaml,sys
from collections import defaultdict,Counter
print('config,states_without_home,capacity_errors,eligibility_errors,bounds_errors,demand_errors,rejected_actions,first_example,min_positive_mu,remote_only_states')
for i in [*range(16,20),*range(22,31),*range(33,55)]:
    y=yaml.safe_load(next(Path('configs').glob(f'{i}-*.yaml')).read_text())
    root=Path(sys.argv[1])/str(i)
    assert (root/'run_meta.yaml').is_file()
    workers={j['id']:(j['cpu_cap_cores'],j['ram_cap_mb'],c['id']) for c in y['topology']['clusters'] for j in c['servers']}
    owner={m['id']:workers[m['containers'][0]['server_id']][2] for a in y['apps'] for m in a['microservices']}
    eligible={k:set(v['members']) for v in y['topology'].get('vicinities',[]) for k in v['members']}
    home=set()
    live=set()
    sums=defaultdict(complex)
    arrivals=defaultdict(float)
    bound=outside=0
    small=1e9
    for f in root.glob('apps/*/*/*.log.csv'):
        b=json.loads(f.with_name(f.name.replace('.log.csv','.meta.json')).read_text())
        ms=b['microservice_id']
        j=b['server_id']
        k=b['cluster_id']
        for x in csv.DictReader(open(f)):
            t=int(x['time_unit'])
            c,r=float(x['cpu_core_capacity']),float(x['ram_size_capacity_mb'])
            assert workers[j][2]==k
            assert (t,b['container_id']) not in live
            live.add((t,b['container_id']))
            sums[t,j]+=complex(c,r)
            arrivals[t,ms]+=float(x['incoming_requests'])
            if k==owner[ms]:home.add((t,ms))
            outside+=k not in eligible.get(owner[ms],{owner[ms]})
            bound+=not (b['cpu_min_cores']<=c<=b['cpu_max_cores'] and b['ram_min_mb']<=r<=b['ram_max_mb'])
            mu=min((c-b['cpu_min_cores'])/b['cpu_per_request_cores'],(r-b['ram_min_mb'])/b['ram_per_request_mb'])
            if mu>1e-6:small=min(small,mu)
    expected={(int(x['time_unit']),m['id']):float(x['requests']) for a in y['apps'] for m in a['microservices'] for x in csv.DictReader(open(Path(y['traces_dir'])/m['trace_file']))}
    failed=[r for r in csv.DictReader(open(root/'actions.csv')) if r['result_code'] not in ('OK','LOGGED')]
    assert set(expected)==set(arrivals)
    missing=sorted(expected.keys()-home)
    assert all(arrivals[k]>0 for k in missing)
    print(i,len(missing),sum(s.real>workers[j][0]+1e-5 or s.imag>workers[j][1]+1e-5 for (t,j),s in sums.items()),outside,bound,sum(abs(arrivals[k]-v)>1e-4 for k,v in expected.items()),' '.join(k+'='+str(v) for k,v in Counter(r['result_code'] for r in failed).items()),' '.join(failed[0][k] for k in ['tau','ms_id','action_type','reason']) if failed else '',round(small,3),' '.join(m+'@'+str(t) for t,m in missing),sep=',')
