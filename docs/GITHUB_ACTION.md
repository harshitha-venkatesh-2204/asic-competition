# What the Tiny Tapeout GitHub Actions must produce (and how to judge them)

OpenROAD / LibreLane hardening could not be run on the local build box, so placement, routing, GDS,
DRC/LVS and signoff timing are **not yet verified**. Everything up to gate-level simulation of a
yosys netlist *was* run locally (see `docs/VERIFICATION.md`). This file is the checklist for the
first push of the repository (which needs Harshitha's OK — nothing has been pushed).

| Workflow | Job | Must produce | PASS criterion |
|---|---|---|---|
| `gds.yaml` | `gds` | `tt_submission/*.gds`, `*.lef`, `*.v` (PnR netlist), `stats/metrics.csv`, `stats/synthesis-stats.txt` | Job green; GDS artefact present; `info.yaml` parsed with `tiles: "6x4"`, `top_module: tt_um_hvenkatesh_protoemu` (rename to `tt_um_<github-user>_protoemu` first) |
| `gds.yaml` | `gds` → metrics | utilisation, wire length, cell count | Utilisation below ~60 % target density (local estimate: ~22 % of 6x4, see below) |
| `gds.yaml` | `precheck` | TT precheck report | All checks PASS (KLayout DRC, pin/LEF match, `info.yaml` / docs fields, no forbidden layers, power-pin names) |
| `gds.yaml` | DRC / LVS (inside LibreLane flow) | Magic/KLayout DRC report, Netgen LVS report | 0 DRC violations; LVS "Circuits match uniquely"; 0 antenna violations after diode insertion |
| `gds.yaml` | STA (OpenSTA, inside flow) | `*.sta.rpt` across corners | `clock_hz` = 50 MHz → 20 ns period: setup WNS ≥ 0 and hold WNS ≥ 0 at every reported corner (nom/slow/fast); 0 max-slew / max-cap violations |
| `gds.yaml` | `gl_test` | cocotb results on the post-PnR netlist | `TESTS=18 PASS=18 FAIL=0` (same `test/test.py`, `GATES=yes`); the random-program test compares 15 000 clocks of pins against `test/rtl_pin_trace.json`, which is committed |
| `gds.yaml` | `viewer` | 3D/2D GDS render | Renders; visually 6x4 footprint |
| `test.yaml` | RTL cocotb | `results.xml` | 18/18 PASS |
| `docs.yaml` | datasheet | PDF from `docs/info.md` | Builds without warnings |
| `fpga.yaml` | optional | bitstream | Not required for tapeout |

## Local pre-estimates to compare against
* yosys + ABC on `sg13g2_stdcell_typ_1p20V_25C`: **8 492 cells, 1 305 flops, 126 308 µm²**
  (63 930 µm² / 50.6 % sequential). Post-route is typically ~1.3× yosys area → ~170 k µm².
* 6x4 IHP tile area ≈ 1212 × 627 µm ≈ 760 k µm² (template: a tile ≈ 202 × 155 µm) → ~22 % used.
  **If the Action reports utilisation far above ~30 %, investigate before submitting.**
* ABC critical-path estimate 2.44 ns (no wire load, no clock tree) vs 20 ns → large margin; a
  failing 50 MHz STA would indicate a flow/config problem, not a logic-depth problem.

## If something fails
* Precheck fails on `info.yaml` → fill the TODO fields (author, GitHub user, discord) — needs Harshitha.
* LVS/DRC fail → rerun with a lower `PL_TARGET_DENSITY_PCT`; do not hand-edit GDS.
* GL test fails but RTL passes → diff the VCDs; check for X from unreset imem words (all tests load
  imem before running, so any X propagation is a real finding).
