"""Run from HierarchicalEdgeSim, using only Python 3 stdlib. Computes statistics from a specified run."""
from pathlib import Path
import csv, math, json
from collections import defaultdict
def records(path):
    for f in sorted(path.glob("apps/*/*/*.log.csv")):
        meta=json.loads(f.with_name(f.name.replace('.log.csv','.meta.json')).read_text())
        with f.open() as stream:
            for x in csv.reader(stream):
                if x[0]=='time_unit': continue
                t,c,r,used,_,a,s,d,n,m,_,_,z,w=map(float,x)
                if a>0:
                    tail=math.exp(-1/w) if w else 0
                    assert abs(s+d-a)<1e-5 and abs(z-d-s*tail)<1e-5
                    assert abs(m-n-(s*w*(1-tail)+d)/a)<1e-6
                yield (int(t),meta['microservice_id'],meta['cluster_id'],c,r,a,s,d,n,m,z,w,used)
def calc(rows,lo,hi,svc=None,p99=False):
    pool=defaultdict(float)
    actual=defaultdict(float)
    for t,ms,k,c,r,a,s,d,n,m,z,w,u in rows:
        pool[t]+=c
        actual[t]+=u
    q=D=Z=C=R=L=X=Y=U=wrong=0
    parts=[]
    for t,ms,k,c,r,a,s,d,n,m,z,w,u in rows:
        if t<lo or t>hi or (svc and ms!=svc):continue
        q+=a;D+=d;Z+=z;C+=c;R+=r;L+=m*a;X+=c*(k=='c3');Y+=d*(pool[t]>=76-1e-6);U+=d*(actual[t]>=76-1e-6)
        if hi==721:
            mu=min((c-.5)/.0004,(r-256)/.02)
            wrong+=a*math.exp(-max(0,mu-a)/60)
        if a:parts.append((a,n,s,w))
    low,high=0,1.01
    if p99:
        for i in range(44):
            mid=(low+high)/2
            mass=sum(a if mid>=n+1 else s*(1-math.exp(-(mid-n)/w)) if w and mid>n else 0 for a,n,s,w in parts)
            if mass>=.99*q: high=mid
            else: low=mid
    T=hi-lo+1
    return [round(q),D,D*100/q,Z*100/q,C/T,R/T,L*1000/q,X/T,high*1000 if p99 else '',Y*100/D if D>1e-5 else '',U*100/D if D>1e-5 else '',wrong*100/q if hi==721 else '']
