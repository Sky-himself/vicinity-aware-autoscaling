# Phase 2 verification

Use the dependencies and directory layout in [the baseline guide](ieee_access/README.md). The simulation was run at HierarchicalEdgeSim revision 781206e with alibaba-trace revision 9fba6d2. The verification files here were added afterwards. Run from the simulator root with an unused results path.

```bash
bash experiments/ieee_access/run.sh --strict results/phase2-check
```

The original runner compares with the Phase 1 manuscript. On Phase 2 it finishes with exit code 1, 708 field differences and 112 draft cell differences. Any execution failure or missing summary needs investigation. Run the following independently after completion.

```bash
python3 experiments/verify_phase2.py results/phase2-check
```

The second command must return zero. It checks coverage, the design result, action outcomes, unique mutations per container per tick and agreement with host authorization counts. It verifies SHA-256 fingerprints for the main action logs, numerical CSVs, summary and comparison JSON from the first corrected replay. Byte matching assumes the original environment. Machine-specific input metadata and rendered plots are excluded. Check inputs.json separately for provenance.

Two executions agreed on all pinned files. The 35 main runs recorded zero missing home placements, zero rejected mutations and 10,073 post-seed host checks. All logged worker resource, replica bound, demand and eligibility checks passed. This is finite simulation evidence under seed 42. The supplementary predictor and threshold runs have aggregate comparisons only.

The local planner reserves earlier grants and protects the last home replica. The environment rechecks each termination and orders shrink before growth. The vicinity pass avoids scheduling a second resize for the same replica. The 25-request reactive step and positive-load hold target allow smaller individual packed allocations. These changes invalidate the original table values in 59 cells of Table 4 and 53 cells of Table 5. Keep the frozen Phase 1 reference unchanged.
