# Local Tiny Tapeout hardening (no GitHub Actions)

GitHub Actions for this repo have been blocked since 2026-11-10 (account spending limit), so the GDS flow was rebuilt
on the development box with free tools only: the **same LibreLane version the TT action uses** for
`ihp-sg13cmos5l` (`tt-gds-action@ttihp27a` → LibreLane 3.1.0.dev4, from nix), the same IHP PDK family, and the
TT `tt-support-tools` precheck. Nothing here is a CI result; every number below comes from the local run's
`runs/wokwi/final/metrics.json` or log, with the log path given.

## Does the local flow match CI?
Yes, to the reported precision. The local 6x4 run reproduces the last green CI run (2026-11-09, `phys/hold-maxcap`
config, `docs/GDS_SIGNOFF.md`) exactly: setup WNS +6.61 ns, hold WNS +0.266 ns, 13,233 std cells, 3,615 hold
buffers, 27.3 % utilization, 119 max-fanout warnings, 0 max-cap / max-slew violations.

## 6x4 vs 8x4 (same RTL, same `src/config.json`; only `info.yaml` `tiles` differs)
RTL unchanged since 2026-11-02. Hardened from master `aeee36a`.

| metric | 6x4 (local, 2026-11-20) | 8x4 (local, 2026-11-21) |
|---|---|---|
| flow | EXIT 0, 1 h 56 min | EXIT 0, 3 h 33 min (ran alongside the 6x4 run) |
| core area | 902,417 µm² | 1,208,170 µm² |
| utilization (std cells) | 27.3 % | **20.5 %** |
| std cells (excl. fill) / hold buffers | 13,233 / 3,615 | 13,273 / 3,677 |
| setup WNS, worst corner (slow 1.08 V 125 °C) | +6.61 ns, 0 violations | +6.41 ns, 0 violations |
| hold WNS, worst corner (fast 1.32 V −40 °C) | +0.266 ns, 0 violations | +0.260 ns, 0 violations |
| routing DRC / Magic DRC / illegal overlap | 0 / 0 / 0 | 0 / 0 / 0 |
| LVS | clean (all difference counts 0) | clean (all difference counts 0) |
| antenna violating nets / pins | 0 / 0 | 0 / 0 |
| max slew / max cap violations | 0 / 0 | 0 / 0 |
| max fanout warnings | 119 | 129 |
| power-grid violations | 0 | 0 |

KLayout DRC inside LibreLane is gated off by the TT config (log: "Gating variable for step 'KLayout.DRC' set to
'False'"), which is why the flow prints "klayout__drc_error__count not reported". The full IHP KLayout DRC deck is run
by the TT precheck instead (below), as in CI.

## Precheck and post-PnR gate-level simulation

All numbers in this section come from local development-box logs under `/workspace/hardening` (not committed; they are large). GitHub Actions has been blocked by the account spending limit since 2026-11-10, so there is no CI precheck or post-PnR GL for 8x4. The local flow uses the same LibreLane version as the Tiny Tapeout action (`tt-gds-action@ttihp27a` → LibreLane 3.1.0.dev4) and the official `tt-support-tools` precheck.

### Official TT precheck (8x4 GDS)

Two runs of `tools/precheck_local.sh` on `proj8/runs/wokwi/final/gds/tt_um_hvenkatesh_protoemu.gds` (template `tt_block_8x4_pgvdd.def`):

| run | log | result |
|---|---|---|
| first, 2026-11-21 22:19 CST | `/workspace/hardening/precheck_8x4.log` (report also copied to `/workspace/hardening/reports_8x4/results.md`) | EXIT 1. Nine of ten checks passed, including KLayout SG13CMOS5L DRC. The only failure was Verilog syntax check: `[Errno 2] No such file or directory: 'yowasp-yosys'`. |
| after `tools/precheck_local.sh` put the precheck venv (and yowasp-yosys) on PATH and copied the post-PnR netlist next to the GDS, 2026-11-22 21:32–22:15 CST | `/workspace/hardening/precheck_8x4_v2.log` (report `/workspace/hardening/tt/precheck/reports/results.md`) | EXIT 0, log line `Precheck passed`. All 10 checks passed. |

Green-run check list, copied from `/workspace/hardening/tt/precheck/reports/results.md` (times from `/workspace/hardening/tt/precheck/reports/results.xml` and the v2 log):

| Check | Result |
|---|---|
| KLayout pin label overlapping drawing | pass (6.11 s) |
| KLayout SG13CMOS5L DRC | pass (2528.06 s) |
| KLayout zero area | pass (5.51 s; log: 0 zero-area objects) |
| KLayout Checks | pass |
| Pin check | pass |
| Boundary check | pass (8x4 power-grid template) |
| Layer check | pass |
| Cell name check | pass |
| Analog pin check | pass |
| Verilog syntax check | pass (yowasp-yosys 0.71) |

The 6x4 precheck log (`/workspace/hardening/precheck_6x4.log`) still records the same missing-`yowasp-yosys` failure from before the script fix; that run was not repeated. The 6x4 LibreLane flow itself was already EXIT 0 with DRC/LVS clean (table above) and matches the last green CI run.

### Post-PnR gate-level simulation (8x4)

`tools/gl_pnl_local.sh` on the 8x4 `pnl` netlist `proj8/runs/wokwi/final/pnl/tt_um_hvenkatesh_protoemu.pnl.v` with `POWER_PINS=yes`. Summary: `/workspace/hardening/gl_8x4.log` (finished 2026-11-22 00:22 CST). Per-suite outputs `gl_8x4_test*.out` / `.xml`.

| suite | result | log |
|---|---|---|
| `test` (engine) | 22/23 pass, 0 fail, 1 skip | `/workspace/hardening/gl_8x4.log`, `/workspace/hardening/gl_8x4_test.out` (2026-11-21 21:34 CST) |
| `test_usb` | 9/9 | `/workspace/hardening/gl_8x4.log`, `/workspace/hardening/gl_8x4_test_usb.out` (2026-11-21 21:49 CST) |
| `test_monitor` | 14/14 | `/workspace/hardening/gl_8x4.log`, `/workspace/hardening/gl_8x4_test_monitor.out` (2026-11-21 22:11 CST) |
| `test_demo` | 1/1 | `/workspace/hardening/gl_8x4.log`, `/workspace/hardening/gl_8x4_test_demo.out` (2026-11-21 22:15 CST) |
| `test_protocols` | 11/11 | `/workspace/hardening/gl_8x4.log`, `/workspace/hardening/gl_8x4_test_protocols.out` (2026-11-22 00:22 CST) |

The skipped engine test is `test_fuzz_kinds_vs_golden_model`, skipped by design (`@cocotb.test(..., skip=GL)` in `test/test.py`) because it reads internal core state that is not on the post-PnR netlist. Same skip as the synth-netlist gate-level suites. No failures.


## Renamed top module, 8x4 (2026-12-13)

Same RTL as d412, with the top module renamed to `tt_um_harshitha_venkatesh_2204_protoemu` (Tiny Tapeout naming: `tt_um_` + GitHub user + project). Hardened from a worktree of branch `push/dec13-rename` in `/workspace/hardening/proj_rename`; flow log `/workspace/hardening/harden_8x4_rename.log` (start 14:00 CST, `EXIT 0` 15:39 CST). Numbers from `runs/wokwi/final/metrics.json`, copied to [`logs/rename_8x4_metrics.json`](../logs/rename_8x4_metrics.json).

| metric | renamed, 8x4 |
|---|---|
| utilization (std cells) | 20.5 % (0.204658) of 1,208,170 µm² |
| std cells | 13,273 |
| routing DRC / Magic DRC | 0 / 0 |
| LVS errors, device and net differences | 0, 0, 0 |
| antenna violating nets / pins | 0 / 0 |
| setup WNS, worst corner | +6.41 ns, 0 violations |
| hold WNS, worst corner | +0.260 ns, 0 violations |
| max slew / max cap violations | 0 / 0 |
| max fanout warnings | 129 |

Every number matches the earlier 8x4 run, as expected for a rename.

**Precheck (2026-12-13):** official TT precheck on the renamed GDS, `/workspace/hardening/precheck_rename.log`: "Precheck passed".

**Post-PnR gate-level simulation (finished 2026-12-13 18:52 CST):** `/workspace/hardening/gl_8x4_rename.log` (ends "GL DONE"), netlist `runs/wokwi/final/pnl/tt_um_harshitha_venkatesh_2204_protoemu.pnl.v`, now committed as `test/gate_level_netlist.v`: engine 22 pass + 1 skipped by design (23 tests), USB 9/9, monitor 14/14, demo 1/1, protocols 21/21. No failures. Local run, not CI.

## Two engines, 8x4 (2026-12-13/14)

The dual-engine RTL of branch `rtl/dec13-dual-engine` (commit 2325d80), hardened in `/workspace/hardening/proj_dual2`; flow log `/workspace/hardening/harden_8x4_dual2.log` (start 15:32 CST, `EXIT 0` 17:45 CST on 13 December). The first attempt (`proj_dual`) left 18 max-slew and 4 max-cap violations on long nets; this run adds wire-length buffering (500 µm), 30 % slew and cap repair margins and a repair pass after global routing (`src/config.json`). Numbers from `runs/wokwi/final/metrics.json`, copied to [`logs/dual2_8x4_metrics.json`](../logs/dual2_8x4_metrics.json).

| metric | two engines, 8x4 |
|---|---|
| utilization (std cells) | 35.7 % (0.356874) of 1,208,170 µm² |
| std cells / std-cell area | 22,926 / 431,165 µm² |
| routing DRC / Magic DRC | 0 / 0 |
| LVS errors, device and net differences | 0, 0, 0 |
| antenna violating nets / pins | 0 / 0 |
| setup WNS, worst corner | +8.36 ns, 0 violations |
| hold WNS, worst corner | +0.250 ns, 0 violations |
| max slew / max cap violations | 0 / 0 |
| max fanout warnings | 208 |

**Precheck:** official TT precheck, `/workspace/hardening/precheck_dual2.log`: "Precheck passed", `EXIT 0`.

**Post-PnR gate-level simulation (finished 2026-12-14 04:36 CST):** `/workspace/hardening/gl_8x4_dual2.log` (ends "GL DUAL DONE"), netlist `runs/wokwi/final/pnl/tt_um_harshitha_venkatesh_2204_protoemu.pnl.v`, committed as `test/gate_level_netlist.v` at the time ([summary](../logs/gl_8x4_dual2_summary.log)): engine 22 pass + 1 skipped by design (23 tests), USB 9/9, monitor 14/14, demo 1/1, protocols 23/23, two engines 2/2 (`gl_8x4_dual2_test_dual.out`). No failures. Local run, not CI.

This was the design of record from 14 to 17 December. Since 17 December the design of record is the 128-word memory + CRC-15 layout below, and `test/gate_level_netlist.v` is its placed-and-routed netlist. The one-engine layout above stays documented as the earlier sign-off.

## 128-word program memory + CRC-15, 8x4 (2026-12-14 to 17; PR #67)

RTL commit e061372 (unchanged since), hardened twice.

| run | config | result |
|---|---|---|
| proj_imem (2026-12-13/14) | slew repair margin 30 % | EXIT 0 but **fails the slew gate**: 2 max-slew violations on one net, slow corner 1.08 V 125 °C (2.58 vs 2.51 ns). Not used for sign-off. Its GL ran for the record only (USB 9/9, monitor 14/14, demo 1/1, protocols 23/23, dual 2/2; its test_imem_crc hung on the old test bug, see below, and was stopped 15 December). |
| **proj_imem2** (2026-12-14 07:02-14:03 CST, log /workspace/hardening/harden_8x4_imem2.log) | DESIGN_REPAIR_MAX_SLEW_PCT and GRT_DESIGN_REPAIR_MAX_SLEW_PCT 50 (committed in src/config.json) | EXIT 0, clean (logs/imem2_8x4_metrics.json) |

proj_imem2 numbers, from final/metrics.json: Magic DRC 0, routing DRC 0, LVS 0 errors, antenna 0 nets / 0 pins, max slew 0, max cap 0,
setup WNS +4.85 ns (0 violations), hold WNS +0.247 ns (0 violations), power-grid violations 0, utilization **67.8 %**, 45,108 std cells.
(Two engines without the bigger memory: 35.7 %, setup +8.36 ns.)

**Precheck:** official TT precheck on the proj_imem2 GDS, /workspace/hardening/precheck_imem2.log (finished 16:00 CST): "Precheck passed", 0 errors.

**Post-PnR gate-level simulation (finished 2026-12-16 22:48 CST): all 7 suites pass.** Run from /workspace/gl_imem2 by
/workspace/hardening/chain_imem2_1214.sh, which started it at 21:24 CST on 15 December after the record-only proj_imem GL ended.
Netlist: `proj_imem2/runs/wokwi/final/pnl/tt_um_harshitha_venkatesh_2204_protoemu.pnl.v`. The copy in /workspace/gl_imem2/test/gate_level_netlist.v
that the runs loaded has the same SHA-256 (`a45f8827...ee1c2`), and it is now committed as `test/gate_level_netlist.v`.
Summary lines: [`logs/gl_8x4_imem2_summary.log`](../logs/gl_8x4_imem2_summary.log).

| suite | post-PnR GL, proj_imem2 | log |
|---|---|---|
| engine (`test`) | 22 pass + 1 skipped by design (23 tests), 0 fail | /workspace/hardening/gl_8x4_imem2.log, gl_8x4_imem2_test.out |
| USB (`test_usb`) | 9/9 | gl_8x4_imem2_test_usb.out |
| monitor (`test_monitor`) | 14/14 | gl_8x4_imem2_test_monitor.out |
| demo (`test_demo`) | 1/1 | gl_8x4_imem2_test_demo.out |
| protocols (`test_protocols`) | 23/23 | gl_8x4_imem2_test_protocols.out |
| two engines (`test_dual`) | 2/2 | gl_8x4_imem2_test_dual.out |
| 128-word memory + CRC-15 (`test_imem_crc`) | 5/5 | gl_8x4_imem2_test_imem_crc.out |

Run later at gate level on the same netlist (started 2026-12-18 21:21 CST, finished 23:54 CST): `test_can_node` 4/4 and `test_ps2_perbit` 3/3, 0 fail ([summary](../logs/gl_8x4_imem2_can_ps2_summary.log), [CAN node](../logs/gl_8x4_imem2_test_can_node_1218.log), [PS/2 per-bit](../logs/gl_8x4_imem2_test_ps2_perbit_1218.log)). Both also pass on the RTL (logs/can_node_*.log, logs/ps2_pb_*.log).
At RTL they take about 15.6 ms and 19.9 ms of simulated time. At the gate-level speed seen in these runs (about 3,000 to 8,000 ns/s) that is
about 1.5 to 3.5 hours for the two suites together, so they were left for a later run (done 18 December, above). Every firmware, the CAN node and PS/2 per-bit programs included, is loaded
at run time; the hardware they run on (128-word memory, CRC-15 unit) is covered at gate level by `test_imem_crc` 5/5.

**This is the design of record** (PR #67 merged 17 December 2026).

Test fix found on the way (2026-12-14 evening): test_crc15_can_frames_check_to_zero never finished. Its frame picker looped forever looking
for an unstuffed CAN frame whose length is a multiple of 8, but SOF..CRC is always 34 + 8 x DLC bits (2 mod 8). The loop never awaits, so the
cocotb sim-time timeout never fired and the RTL runs sat at zero sim time for about 17 hours. Fixed by padding unstuffed frames with leading
zero bits (CRC-15/CAN starts at 0, so the remainder is unchanged). RTL test_imem_crc now 5/5 in 12 s (logs/imem_rtl_test_imem_crc_1214.log).
Without the fix the queued GL run of test_imem_crc would have hung the same way.

## Reproduce
One-time setup and per-run commands are in the header of [`tools/harden_local.sh`](../tools/harden_local.sh). In short:
```
# a worktree of this repo with tt -> tt-support-tools, then
tt/tt_tool.py --create-user-config --pdk ihp-sg13cmos5l ; mkdir -p runs/wokwi
env -i HOME=$HOME USER=$USER PATH=/usr/bin:/bin nohup tools/harden_local.sh <worktree> > harden.log 2>&1 &
# precheck (KLayout 0.30.8 + magic from tt/precheck/default.nix):
tools/precheck_local.sh <worktree> > precheck.log 2>&1
# post-PnR gate-level sim of runs/wokwi/final/pnl/*.pnl.v (power pins on):
cp <worktree>/runs/wokwi/final/pnl/tt_um_hvenkatesh_protoemu.pnl.v test/gate_level_netlist.v
cd test && POWER_PINS=yes GATES=yes PDK=ihp-sg13cmos5l PDK_ROOT=<pdk> TESTMOD=<module> python3 run_cocotb.py
# or all suites at once: tools/gl_pnl_local.sh <repo checkout> <worktree> <label>
```
`POWER_PINS=yes` defines `USE_POWER_PINS`, so the IHP cell models get VDD/VSS ports (the post-PnR netlist connects
them, including fill cells) and `test/tb.v` ties the design's VPWR/VGND to 1/0, as the TT template testbench does.
