"""Generate the three numerical tables and four data-driven figures."""
import csv
import sys
from pathlib import Path
from statistics import mean
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from run import REF, read, write

out = Path(sys.argv[1])
forecasts = read(out/"forecast.csv")
metrics = read(out/"metrics.csv")
replays = read(out/"replay.csv")
series = {r["service"][3:]:r for r in forecasts}
scenarios = {"12":"Two shared", "15":"Two split", "13":"Four", "14":"Eight"}
policies = ("hpa","proscale","reactive","persistence","tcn")
totals = {(r["campaign"],r["variant"].removeprefix("vicinity_"),r["start"]):r
          for r in metrics if r["service"]=="all" and r["variant"].startswith("vicinity_")}
for r in replays:
    if r["predictor"]=="hourly":
        c = {"34":"12","51":"15","39":"13","44":"14"}[r["config"]]
        totals[c,"hourly",r["start"]] = r

checks = read(REF/"cells.csv")
tables = {}
for r in checks:
    c,p,k = r["scenario"],r["policy"],r["metric"]
    field,_,start = k.partition(" from ")
    value = (series[c] if r["table"]=="3" else totals[c,p,start or "61"])[field]
    precision = len(r["printed"].partition(".")[2])
    r["recomputed"] = value
    r["match"] = abs(float(value)-float(r["printed"])) <= .500001*10**-precision
    group = tables.setdefault(r["table"],{})
    group.setdefault((c,p),{"scenario":scenarios.get(c,"MS_"+c),"policy":p})[k] = (
        f"{float(value):.{precision}f}")
assert len(checks)==220 and [len(tables[t]) for t in "345"]==[8,20,12]
write(out/"cells.csv",checks)
for t,group in tables.items():
    rows = list(group.values())
    write(out/f"table-{t}.csv",rows)
    def tex(s):
        return str(s).replace("_",r"\_").replace("%",r"\%")
    with (out/f"table-{t}.tex").open("x") as f:
        print(r"\begin{tabular}{ll"+"r"*(len(rows[0])-2)+"}",file=f)
        for row in [rows[0].keys(),*(r.values() for r in rows)]:
            print(" & ".join(map(tex,row))+r" \\",file=f)
        print(r"\end{tabular}",file=f)
write(out/"scenario-means.csv",[
    {"policy":p,**{k:mean(float(totals[c,p,"61"][k]) for c in scenarios)
                   for k in ("drop_pct","miss_pct","cores","MB","mean_ms")}}
    for p in policies])

blue, orange = "#006b7c","#c05018"
plt.rcParams.update({"font.size":9,"axes.spines.top":False,"axes.spines.right":False,
                     "axes.axisbelow":True,"pdf.fonttype":42})
def save(fig,name):
    fig.savefig(out/(name+".pdf"),bbox_inches="tight",metadata={"CreationDate":None})
    fig.savefig(out/(name+".png"),bbox_inches="tight",dpi=155)
    plt.close(fig)

fig,axes = plt.subplots(2,4,figsize=(10,3.8),sharex=True,sharey=True,layout="constrained")
for ax,ms in zip(axes.flat,("588","150","215","693","133","205","460","859")):
    trace = read(Path(f"traces/alibaba/MS_{ms}.csv"))
    ax.axvspan(0,1,color="#e1ebef")
    ax.plot([(int(r["time_unit"])-1)/60 for r in trace],
            [float(r["requests"])/1000 for r in trace],color=blue,lw=.75)
    ax.set(xticks=[0,4,8,12],xlim=(0,12),ylim=(0,42))
    ax.set_title("MS_"+ms,loc="left")
    ax.grid(axis="y",alpha=.3)
fig.supxlabel("Elapsed time (hours)",size=10)
fig.supylabel("Thousands of requests/min",size=10)
save(fig,"service-traces")

fig,ax = plt.subplots(figsize=(5.1,3))
for i,label,color,style in [("37","TCN",blue,"-"),("34","Persistence",orange,"--")]:
    rr = [r for r in read(out/"burst.csv") if r["config"]==i]
    times = [int(r["t"]) for r in rr]
    ax.step(times,[float(r["capacity"])/1000 for r in rr],where="post",
            label=label,color=color,ls=style)
ax.plot(times,[float(r["demand"])/1000 for r in rr],"o-",color="#233544",ms=3,label="Demand")
ax.legend(ncol=3,frameon=False,loc="lower center",bbox_to_anchor=(.5,1))
ax.set(xlabel="Simulation minute",ylabel="Thousands of requests/min",xlim=(70,91))
ax.grid(axis="y",alpha=.3)
save(fig,"burst-capacity")

fig,ax = plt.subplots(figsize=(5.4,3.3))
for r in replays:
    if r["config"]=="34" and r["start"]=="61" and r["predictor"]=="persistence":
        ax.scatter(float(r["cores"]),float(r["drop_pct"]),facecolor="white",edgecolor="#435267")
for key,label,offset in [("persistence","Persistence 0.60",(5,8)),
                         ("tcn","TCN 0.60",(-55,6)),("tcn_theta75","TCN 0.75",(-48,8)),
                         ("hourly","Hourly 0.60",(-60,10))]:
    r = totals["12",key,"61"]
    xy = float(r["cores"]),float(r["drop_pct"])
    ax.scatter(*xy,marker="D",color=blue if key.startswith("tcn") else orange)
    ax.annotate(label,xy,offset,textcoords="offset points")
ax.set(xlabel="Mean allocated CPU (cores)",ylabel="Dropped requests (%)",ylim=(0,2),xlim=(24,33))
ax.set_title("Open circles show the Persistence target sweep",fontsize=9)
ax.grid(axis="y",alpha=.3)
save(fig,"headroom-tradeoff")

fig,ax = plt.subplots(figsize=(5.3,3.1))
def losses(policy):
    return {r["service"]:float(r["drops"]) for r in metrics if r["campaign"]=="14"
            and r["variant"]=="vicinity_"+policy and r["service"]!="all" and r["start"]=="61"}
a,b = losses("persistence"),losses("tcn")
diff = sorted(((a[k]-b[k])/1000,k) for k in a)
ax.axvline(0,color="#485465",lw=.8)
for v,k in diff:
    ax.barh(k.upper().replace("MS","MS_"),v,color=blue if v>=0 else orange)
    ax.text(v+(4 if v>=0 else -4),k.upper().replace("MS","MS_"),
            f"{v:+.1f}" if v else "0",va="center",ha="left" if v>=0 else "right")
ax.set(xlabel="Persistence minus TCN drops (thousands)",xlim=(-115,255))
save(fig,"service-loss-change")
