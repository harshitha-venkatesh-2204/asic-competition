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
