"""Reconstruct forecasts and gate decisions at ends of windows 60..720."""
import csv, statistics as st, torch, json
from pathlib import Path
from hierarchical_edge_sim.autoscaler.proactive_auto_scaler.predictors.tcn import TcnDeltaPredictor
from hierarchical_edge_sim.autoscaler.proactive_auto_scaler.confidence import CountConfidence
torch.set_num_threads(1)
selected={f.stem for f in Path('traces/alibaba').glob('MS_*.csv')}
data={}
seen=set()
count=0
with open('../alibaba-trace/data/final_normalized_dataset.csv') as f:
    for r in csv.DictReader(f):
        count+=1
        name=r['msname']
        seen.add(name)
        if name in selected:
            data.setdefault(name,{})[int(r['time_tick'])+1]=int(r['total_requests'])
assert (count,len(seen))==(905913,1264), (count,len(seen))
print("service,min,mean,max,train_max,train_min,lag60,MAE_persist,MAE_hourly,MAE_tcn,gate_persist,gate_hourly,gate_tcn,tcn_t679_h1,tcn_t680_h1,tcn_t676_h4,tcn_t676_h5,MAE621_p,MAE621_h,MAE621_t,y676,y677,y680,y681,y682,tcn675_h5")
for name,y in sorted(data.items()):
    assert y=={int(r['time_unit']):int(r['requests']) for r in csv.DictReader(open('traces/alibaba/'+name+'.csv'))}
    folder=Path('models/tcn_delta_'+name.lower().replace('_','')+{'MS_150':'_v3','MS_588':'_v2'}.get(name,'_v1'))
    m=json.loads((folder/'meta.json').read_text())
    assert (min(y.values()),max(y.values()))==(m['load_min'],m['load_max'])
    assert (folder/m['weights_file']).read_bytes()==(Path('../alibaba-trace/data')/folder.name/m['weights_file']).read_bytes()
    model=TcnDeltaPredictor.from_model_dir(folder.resolve())
    gates=[CountConfidence(60) for _ in range(3)]
    trusted=[0]*3
    errors=[[] for _ in range(3)]
    forecasts={}
    for t in range(1,721):
        preds=[None]*3
        if t>=60:
            seq=[y[k] for k in range(t-59,t+1)]
            forecasts[t]=[v*60 for v in model.predict_horizon([v/60 for v in seq],time_ticks=list(range(t-60,t)),counts=seq)]
            preds=[y[t],y[t-59],forecasts[t][0]]
        for i,g in enumerate(gates):
            trusted[i]+=int(g.observe(y[t],preds[i])>=.5)
            if 622<=t<=717:errors[i].append(abs(preds[i]-y[t+1]))
    a=[y[t] for t in range(1,722)]
    alt=[round(st.mean(abs(y[t+1]-p(t)) for t in range(621,717)),3) for p in (lambda t:y[t], lambda t:y[t-59],lambda t:forecasts[t][0])]
    print(name,min(a),st.mean(a),max(a),max(a[:523]),min(a[:523]),round(st.correlation(a[:-60],a[60:]),4),*[round(st.mean(e),3) for e in errors],*trusted,round(forecasts[679][0]),round(forecasts[680][0]),*map(round,forecasts[676][3:]),*alt,y[676],y[677],y[680],y[681],y[682],round(forecasts[675][-1]),sep=',')
