"""Tests for CPU pairing, causal folds and controls."""
import unittest
from pathlib import Path

import yaml
from analyze import closest
from run import STARTS, SCENARIOS, development, tasks, topology


class DesignTests(unittest.TestCase):
    def test_matching_uses_only_cpu_and_prefers_default(self):
        a = {40: dict(cores=10, drops=0), 60: dict(cores=11, drops=500)}
        b = {60: dict(cores=11), 70: dict(cores=10)}
        self.assertEqual(closest(a, b), (0., 60, 60))
        self.assertGreater(closest(a, {60: dict(cores=12)})[0], 2.)
        self.assertAlmostEqual(closest({40: dict(cores=99)}, {60: dict(cores=101)})[0], 2.)

    def test_development_cutoffs(self):
        for start in STARTS:
            y = development(150, start)
            self.assertEqual(len(y), start-1)
            self.assertEqual(len(y[:-98]), start-99)
            self.assertEqual(len(y[start-99:start-94]), 5)
            self.assertEqual(len(y[start-6:start-1]), 5)

    def test_same_capacity_and_seed_hosts(self):
        for name, config in SCENARIOS.items():
            cfg = yaml.safe_load(next(Path("configs").glob(f"{config}-*.yaml")).read_text())
            def workers():
                return {s["id"]: (s["cpu_cap_cores"], s["ram_cap_mb"])
                        for c in cfg["topology"]["clusters"] for s in c["servers"]}
            before = workers()
            topology(cfg, "pool", name)
            self.assertEqual(before, workers())
            self.assertEqual(len(cfg["topology"]["clusters"]), 2 if name=="split" else 1)

    def test_unique_conditions(self):
        jobs = [job for start in STARTS for job in tasks(Path("."), start)]
        self.assertEqual(len(jobs), 688)
        self.assertEqual(len(set(jobs)), 688)
        self.assertFalse(any(j[-1]=="target80" for j in jobs))


if __name__ == "__main__":
    unittest.main()
