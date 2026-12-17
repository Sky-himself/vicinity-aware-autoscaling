"""Rebuild Phase 4 charts from the aggregated results."""
import csv
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt

root = Path(sys.argv[1])
with (root / "macro.csv").open() as f:
    data = {(r["start"],r["mode"],r["policy"]):r for r in csv.DictReader(f)}

colors = {"persistence":"#626772","hourly":"#0076A5","tcn":"#C3561D","selected":"#007755"}
names = {"persistence":"Persistence","hourly":"Hourly","tcn":"TCN","selected":"Validation selection"}
markers = dict(zip(colors, ["s","^","D","o"]))
plt.rcParams.update({"font.size":10, "axes.spines.top":False, "axes.spines.right":False,
                     "axes.spines.left":False, "axes.spines.bottom":False,
                     "text.color":"#152841", "axes.labelcolor":"#152841",
                     "axes.titleweight":"bold", "axes.titlelocation":"left",
                     "axes.titlepad":14, "axes.axisbelow":True, "pdf.fonttype":42})


def panel(ax, settings, labels, title, ylabel, metric="drop_pct", xkey=None):
    for m, color in colors.items():
        rows = [data[str(start),mode,m] for start,mode in settings]
        x = [float(r[xkey]) for r in rows] if xkey else range(len(rows))
        y = [float(r[metric]) for r in rows]
        ax.plot(x,y,marker=markers[m],label=names[m],color=color,ms=6,lw=2,alpha=.92)
        if xkey:
            ax.scatter([x[2]],[y[2]],facecolors="none",edgecolors=color,s=160,linewidths=1.4)
    ax.grid(axis="y",color="#DAE1E9",lw=.7)
    ax.tick_params(length=0,pad=6)
    ax.set_title(title)
    ax.set_ylabel(ylabel)
    if not xkey:
        ax.set_xticks(range(len(labels)),labels)
        ax.set_ylim(bottom=0)
    else:
        ax.set_xlabel("Mean allocated CPU (cores)")
        ax.set_ylim(bottom=0)


def export(fig, axes, filename, heading, note):
    fig.subplots_adjust(top=.74,bottom=.20,wspace=.3,left=.09,right=.97)
    fig.text(.045,.91,heading,weight="bold",size=16)
    fig.legend(*axes[0].get_legend_handles_labels(),loc="upper left",bbox_to_anchor=(.035,.89),
               frameon=False,ncol=4,columnspacing=2.3)
    fig.text(.045,.055,note,size=9)
    for ext in ("png","pdf"):
        fig.savefig(root / f"{filename}.{ext}",dpi=180)
    plt.close(fig)


fig, axes = plt.subplots(1,2,figsize=(11,5.7))
panel(axes[0], [(t,"vicinity") for t in (422,522,622)],
      ["422–521","522–621","622–721"], "A   Test windows", "Drop rate (%)")
panel(axes[1], [(622,m) for m in ("cpu4","cpu6","vicinity")],
      ["4 cores","6 cores","8 cores"], "B   CPU capacity per worker", "Drop rate (%)")
export(fig,axes,"robustness","How drop rates change across time and capacity",
       "Four scenarios weighted equally. Each test follows 60 warm-up windows. Panel B uses windows 622–721 only.")

fig, axes = plt.subplots(1,2,figsize=(11,5.7))
settings = [(622,m) for m in ("gate0","gate25","vicinity","gate75","gate100")]
for ax, metric, unit, title in zip(axes,["drop_pct","cores"],["Drop rate (%)","Mean allocated CPU (cores)"],
                                    ["A   Request loss","B   CPU allocation"]):
    panel(ax,settings,["Open","0.25","0.50","0.75","1.00"],title,unit,metric)
    ax.set_xlabel("Confidence threshold")
export(fig,axes,"gate","Confidence threshold and resource use",
       "Windows 622–721. Open admits every available forecast. The original threshold is 0.50. Persistence repeats current demand.")
