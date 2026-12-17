"""Post hoc network-inclusive 1 s miss diagnostic on actual logged routing."""
import math
from pathlib import Path
import sys

from analyze import group, save
from run import read, temporal


def diagnose(root):
    rows = []
    for latency, mode in [(1, "ms1"), (5, "vicinity"), (25, "ms25"), (50, "ms50")]:
        for path in sorted((root/"622").glob(f"*/*/{mode}/scores.csv")):
            score = read(path)[0]
            [actions] = path.parent.glob("*/actions.csv")
            end_to_end = standard = offered = remote = 0.
            for t, ms, c, cpu, ram, a, served, drops, net, delay, misses, wait, used in temporal.records(actions.parent):
                if t <= 60 or a <= 0:
                    continue
                assert net == 0 or abs(net-latency/1000)<1e-8
                offered += a
                remote += a if net else 0
                standard += misses
                end_to_end += drops + (served * math.exp(-(1-net)/wait) if wait else 0.)
            assert abs(offered-float(score["offered"])) < 1e-4
            assert abs(100*standard/offered-float(score["miss_pct"])) < 1e-7
            assert end_to_end >= standard - 1e-4
            rows.append(dict(scenario=score["scenario"], policy=score["policy"], seed=score["seed"],
                             link_ms=latency, remote_demand_pct=100*remote/offered, mean_ms=score["mean_ms"],
                             simulator_miss_pct=100*standard/offered, network_inclusive_pct=100*end_to_end/offered))
    assert len(rows)==144
    save(root/"links.csv", rows)
    averages = group(rows, ["link_ms", "policy"], list(rows[0])[4:])
    save(root/"link-means.csv", averages)
    for row in averages:
        if row["policy"] == "selected":
            print(row)


if __name__ == "__main__":
    diagnose(Path(sys.argv[1]))
