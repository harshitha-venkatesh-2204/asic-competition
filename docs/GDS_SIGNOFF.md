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

## Local 8x4 signoff (2026-11-20 to 2026-11-22)

GitHub Actions has been blocked by the account spending limit since 2026-11-10, so this signoff was run on the development box with free tools only: the **same LibreLane version the TT action uses** (`tt-gds-action@ttihp27a` → LibreLane 3.1.0.dev4, from nix), the same IHP PDK family (`ihp-sg13cmos5l`), and the official `tt-support-tools` precheck. These are local results, not a CI run. Full tables, log paths and the reproduce commands are in [`docs/LOCAL_HARDENING.md`](LOCAL_HARDENING.md).

RTL and `src/config.json` are unchanged since 2026-11-02 (the hardened 8x4 tree `proj8` is bit-identical to master's `src/*.v` and `src/config.json`). Only `info.yaml` `tiles` changed, 6x4 → 8x4. LibreLane on the 8x4 tree: EXIT 0 (`/workspace/hardening/harden_8x4.log`, Fri Nov 20 22:08 CST to Sat Nov 21 01:41 CST). Metrics from `proj8/runs/wokwi/final/metrics.json`:

| metric | local 6x4 (2026-11-20; matches last green CI, 2026-11-09) | local 8x4 (2026-11-21) |
|---|---|---|
| setup WNS, worst corner (slow 1.08 V 125 °C) | +6.61 ns, 0 violations | +6.41 ns, 0 violations |
| hold WNS, worst corner (fast 1.32 V −40 °C) | +0.266 ns, 0 violations | +0.260 ns, 0 violations |
| utilization (std cells) | 27.3 % of 902,417 µm² | **20.5 %** of 1,208,170 µm² |
| std cells (excl. fill) / hold buffers | 13,233 / 3,615 | 13,273 / 3,677 |
| routing DRC / Magic DRC / LVS / antenna | 0 / 0 / clean / 0 | 0 / 0 / clean / 0 |
| max slew / max cap violations | 0 / 0 | 0 / 0 |

Official TT precheck on the 8x4 GDS: first run (`/workspace/hardening/precheck_8x4.log`) failed only because `yowasp-yosys` was missing; after the local precheck script fix, `/workspace/hardening/precheck_8x4_v2.log` is EXIT 0, "Precheck passed", 2026-11-22 22:15 CST, all 10 checks including KLayout SG13CMOS5L DRC.

Post-PnR gate-level simulation of the 8x4 `pnl` netlist (`/workspace/hardening/gl_8x4.log`): engine 22/23 pass + 1 skip by design (`test_fuzz_kinds_vs_golden_model`, `skip=GL`), USB 9/9, monitor 14/14, demo 1/1, protocols 11/11. No failures.

Caveat: still a flow signoff on a PDK release, not silicon. No GitHub Actions confirmation until the spending-limit block is lifted.
