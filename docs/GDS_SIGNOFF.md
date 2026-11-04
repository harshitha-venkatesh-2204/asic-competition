# First GDS / signoff run (2026-11-02)

CI run 41469009024 (branch `ci/gds-config`, TinyTapeout `tt-gds-action@ttihp27a`, PDK ihp-sg13cmos5l, LibreLane 3.1.0.dev4, tiles 6x4).
Root cause of the earlier red `gds` check on master: `src/config.json` was missing (`ConfigFileError: Could not find src/config.json`), so the flow stopped before synthesis. Fix: the TT IHP template config with `CLOCK_PERIOD` 20.8 ns (48 MHz for USB FS).

| job | result |
|---|---|
| gds (synth, PnR, signoff) | PASS (57 min) |
| precheck | PASS, 0 errors / 33 checks |
| gl_test (cocotb on the post-PnR netlist) | PASS |
| viewer | FAIL only because GitHub Pages is not enabled (deliberately: no publishing); now `continue-on-error` |

Metrics from `runs/wokwi/final/metrics.json` (real, from the artifact):

| metric | value |
|---|---|
| clock | 20.8 ns (48 MHz) |
| setup WNS, worst corner | **+6.62 ns**, 0 violations, TNS 0 |
| setup WNS, nom_typ_1p20V_25C | +11.71 ns |
| hold WNS, worst corner | **+0.109 ns**, 0 violations (2,008 hold buffers) |
| std cells (excl. fill) | 11,609 (1,707 sequential) |
| utilization | 24.4 % of 6x4 core (902,417 µm²) |
| routing DRC / Magic DRC / antenna | 0 / 0 / 0 violating nets |
| LVS | clean (0 differences) |
| max slew violations | 0 |
| max cap violations | **1**: repair buffer `fanout418/X`, 0.308 pF vs 0.300 pF limit (fast corner, -8 fF; typ -2 fF; slow 0). Also 121 max-fanout warnings. Open item |
| total power (typ) | 6.25 mW |

Caveat: this is a TT flow signoff on the CI's PDK release, not silicon. Hold margin (0.11 ns) is thin; keep an eye on it.

## Hardened run (config from branch `phys/hold-maxcap`, CI run 41570586430)

Config change in `src/config.json` (above the template's do-not-edit line): `PL_RESIZER_HOLD_SLACK_MARGIN` 0.1 to 0.25, `GRT_RESIZER_HOLD_SLACK_MARGIN` 0.05 to 0.2, `DESIGN_REPAIR_MAX_CAP_PCT` 30 (default 20), `GRT_DESIGN_REPAIR_MAX_CAP_PCT` 25 (default 10). RTL unchanged. gds, precheck and gl_test all PASS (viewer fails only because Pages is off). Metrics from that run's `runs/wokwi/final/metrics.json`:

| metric | first run | hardened |
|---|---|---|
| setup WNS, worst corner | +6.62 ns | +6.61 ns |
| hold WNS, worst (fast) corner | +0.109 ns | **+0.266 ns** (typ +0.528, slow +0.990) |
| max cap violations | 1 | **0** (all corners) |
| max slew violations | 0 | 0 |
| max fanout warnings | 121 | 119 |
| std cells | 11,609 | 13,233 |
| hold buffers | 2,008 | 3,615 |
| utilization | 24.4 % | 27.3 % |
| routing DRC / Magic DRC / LVS / antenna | 0 / 0 / clean / 0 | 0 / 0 / clean / 0 |
| total power (typ) | 6.25 mW | 6.26 mW |

Trade-off: +1,624 cells (mostly hold buffers) and +2.9 points of utilization buy 2.4x hold margin and clear the only max-cap violation. Still a CI flow signoff, not silicon.
