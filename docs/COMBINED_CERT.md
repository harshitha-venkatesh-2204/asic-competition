# Combined certificate: scripted + trace + LLM (final 2026-11-03; run finished 2026-11-02 10:59 CST)

`tools/combined_cert.py` pools every PROVED fact from the scripted certificate (formal/pc), exp3 trace facts (formal/pc_trace), LLM exp1 (formal/pc_llm/exp1) and LLM+trace exp5 (formal/pc_trace_llm), dedups them by expression, re-proves them together on the golden program (all re-proved), then checks **every** program mutant against all of them at one uniform BMC depth 12. This removes the depth caveat in TRACE_PROPS.md (old deep kills used depth T+4).

Status: **complete**, all 7 programs and all 137 mutants (`formal/pc_combined/summary.json`, per-mutant attribution in `formal/pc_combined/<prog>/certificate.json`, log `logs/combined_cert.log`). All 501 pooled facts re-proved on the golden programs.

| program | facts (scripted/trace/llm1/llm-trace) | mutants | scripted-only kills @12 | combined kills @12 |
|---|---|---|---|---|
| uart_tx | 28 (16/2/7/3) | 7 | 2 | 2 |
| uart_rx | 21 (17/0/4/0) | 6 | 2 | 2 |
| spi_mode0 | 32 (17/5/5/5) | 10 | 6 | 6 |
| chk_uart | 56 (20/29/3/4) | 16 | 5 | 5 |
| chk_i2c | 108 (21/54/10/23) | 21 | 3 | **4** (+pc2_code, trace fact) |
| chk_spi_mode0 | 142 (19/83/1/39) | 28 | 3 | 3 |
| i2c_master | 114 (15/47/12/40) | 49 | 10 | 10 |
| **total** | 501 (125/220/42/114) | **137** | **31 (22.6 %)** | **32 (23.4 %)** |

Finding (final): at a uniform depth 12, pooling 4 proposers (501 proved facts) adds exactly one kill over the scripted certificate. The 12 extra "deep" kills from exp3 need a deeper BMC, not more facts. LLM facts add 0 unique kills. Single-state pc-conditioned invariants are saturated; temporal/cycle-budget properties are the next step.

The only kill that needs a non-scripted fact is chk_i2c `pc2_code`, killed by a trace-mined fact (exp3). Every LLM-proposed fact that kills anything also co-kills with a scripted fact. So the honest headline is: the LLM proposers are checked, never trusted, and on this ISA they add 0 unique kills at equal depth; the pipeline value is the gate (every false LLM proposal was rejected by the prover), not the proposer.

## Deep certificate (depth 80; 2026-11-04/05)

`tools/deep_cert.py` reuses the combined-cert fact pool, adds a CFG-edge fact (`cfg_edges`, template, PROVED by k-induction on every golden program) and later survivor-guided LLM facts (`llm_surv`) plus two hand post-`set` constant facts (`hand`), then checks each mutant with **one** conjoined BMC at uniform depth 80 (pe_core asserts removed; golden control must PASS). Attribution: LLM-unique = killed by ALL, not killed by NON-LLM.

| run | depth | facts | killed / 137 | LLM-unique | notes |
|---|---|---|---|---|---|
| combined_cert (prior) | 12 | 501 (scripted/trace/llm_exp1/llm_trace) | 32 | 0 | see table above |
| deep_cert `d80` | 80 | +`cfg_edges` (no llm_surv yet) | **123** | **0** | depth effect + CFG; 14 survivors |
| deep_cert `d80ls` overlay | 80 | +llm_surv + 2 hand facts on the 14 survivors | **126** | **1** | see below |
| deep_cert `d80ps` overlay (strict) | 80 | +`postset` (deterministic post-`set` mining) + `llm_postset` on the 14 d80 survivors | **128** | **0** | pc38 LLM kill now also found by a non-LLM postset fact |
| deep_cert `d100` overlay (strict) | 100 | same facts, BMC depth 100 on the 8 non-proved d80ps survivors | **135** | **0** | 7/8 killed at steps 80–84 |

Equiv-class breakdown (`tools/deep_report.py`; miter classes from `formal/equiv_mut`):

| class | killed (non-LLM) @d80 | LLM-unique after d80ls | survived after d80ls |
|---|---|---|---|
| KILLED-AT-DEPTH-12 | 32 | 0 | 0 |
| DISTINGUISHABLE | 65 → **67** | 0 | **0** (was 2) |
| EQUIV-BOUNDED | 23 | **1** | **10** (was 11) |
| EQUIV-PROVED | 3 | 0 | **1** |

New kills on the d80 survivors (authoritative `d80ls`):
- `chk_i2c pc7_const+1` (DISTINGUISHABLE) — hand fact `hand_y0_byte_entry` (after `set y 0` at pc7, y must be 0). Non-LLM.
- `chk_spi_mode0 pc3_const+1` (DISTINGUISHABLE) — hand fact `hand_x0_after_cs` (after `set x 0` at pc3, x must be 0). Non-LLM.
- `i2c_master pc38_const+1` (EQUIV-BOUNDED) — LLM-surv fact `ls_pc38_const_1_S1_1_5_2` (`!(c_pc == 39 && f_ppc == 38) || c_y <= 0`). **First LLM-unique kill** in this pipeline; it detects an internal register change with no pin divergence inside the equiv bound — reported separately from DISTINGUISHABLE kills.

Remaining 11 survivors are all EQUIV-* (10 EQUIV-BOUNDED, 1 EQUIV-PROVED: `uart_rx pc10_jmp+1`). Do not count them as open pin bugs.

Artifacts: `formal/pc_deep/d80/`, `formal/pc_deep/d80ls/`, `formal/pc_deep/new/`, `formal/pc_deep/llm_surv/`, `formal/pc_deep/report_d80.json`, `formal/pc_deep/report_d80_d80ls.json`, logs `logs/deep_cert_d80.log`, `logs/deep_cert_d80ls.log`, `logs/llm_surv_all.log`.

## Strict attribution and depth 100 (2026-11-06/07, packaged 2026-11-08)

Two changes to `tools/deep_cert.py`: fact ids are uniquified (a duplicate assert label from `llm_surv` and `llm_postset` made Yosys reject the golden harness in the first d80ps attempt), and the golden control drops any fact that FAILs/ERRORs at the run depth and retries instead of aborting. A new metric `llm_rediscovered` counts kills where the LLM facts alone kill but a non-LLM fact also kills.

**Strict attribution** (NON-LLM = scripted + trace + cfg + hand + postset). The `--exclude-src` ablation (`d80ps_excl`, hand/postset removed from NON-LLM) inflates LLM-unique and is not used for the headline.

- `d80ps` (14 survivors of d80, depth 80): 5 killed — `chk_i2c pc7_const+1`, `chk_spi_mode0 pc3_const+1`, `i2c_master pc38_const+1`, `pc41_const+1`, `pc21_const+1`. All 5 are also killed by LLM facts alone (`llm_rediscovered` = 5), but every one is also killed by a deterministic `postset` fact, so **LLM-unique = 0**. The d80ls LLM-unique kill (pc38) is therefore downgraded to "rediscovered" under strict attribution.
- `d100` (8 remaining non-EQUIV-PROVED survivors, depth 100; a UART frame is ~78 cycles at clkdiv=0): 7 killed at steps 80–84 — `chk_uart` pc18/pc2/pc15/pc3/pc16/pc21, `uart_tx pc8_jmp+1` — by `cfg_edges` / scripted / trace facts (1 also by LLM facts). **LLM-unique = 0.**

Merged (`python3 tools/deep_report.py d80 d80ps d100`):

| class | killed (non-LLM) | LLM-unique | survived |
|---|---|---|---|
| KILLED-AT-DEPTH-12 | 32 | 0 | 0 |
| DISTINGUISHABLE | 67 | 0 | **0** |
| EQUIV-BOUNDED | 33 | 0 | **1** (`chk_spi_mode0 pc35_jmp+1`, PASS @100) |
| EQUIV-PROVED | 3 | 0 | **1** (`uart_rx pc10_jmp+1`, proved output-equivalent, unkillable by design) |

**135/137 killed, 2 survivors, LLM-unique 0 (strict).** Caveat: 33 of the kills are of EQUIV-BOUNDED mutants (no pin divergence within the miter bound of 30 cycles). These kills are internal-state detections (a golden-proved fact is violated), not demonstrated pin bugs; whether the pins diverge later is unknown. A double-core miter BMC to 120 cycles (`equiv_deep`) was abandoned (yices reached step 69 in ~27 min), so no reclassification is claimed from it.

Follow-up 2026-11-08 (`d100l`): survivor-guided LLM (`llm_d100`, 4 samples, 7 proposals, 5 PROVED) on `chk_spi_mode0 pc35_jmp+1`, rechecked at depth 100 with all 172 facts: **PASS (not killed)**. Totals unchanged: 135/137, LLM-unique 0. Logs `logs/llm_d100.log`.

Artifacts: `formal/pc_deep/d80ps/`, `formal/pc_deep/d100/`, `formal/pc_deep/d80ps_excl/` (ablation only), `formal/pc_deep/new/*_postset.json`, `*_llm_postset.json`, `formal/pc_deep/report_d80_d80ps_d100.json`, logs `logs/deep_cert_d80ps.log`, `logs/deep_cert_d100.log`, `logs/llm_postset.log`, `logs/postset_mine.log`.

## pc35 proved equivalent (2026-11-09)

The last EQUIV-BOUNDED survivor, `chk_spi_mode0 pc35_jmp+1`, is now **EQUIV-PROVED**. Word 35 (`jmp end`) is dead code: pc33 `jmp !x endw` falls through only when x != 0, so pc34 `jmp x-- end` always jumps and pc35 never executes. Evidence:
- Golden fact `c_pc != 35` (and the stronger `c_pc != 35 && (c_pc != 34 || c_x != 0)`) PROVED by k-induction; non-vacuity controls `c_pc != 34`, `!= 36`, `!= 37` are REFUTED.
- Lockstep miter (golden vs mutant, outputs compared every cycle) strengthened with `M_dead` and `M_lock` (pc, x, y, dly, lb, fuzz flag equal): basecase and induction PASS at k=12 in 3.6 s. The same harness on the DISTINGUISHABLE control `pc3_const+1` FAILs (`M_lock`), as it should. The unstrengthened miter k-induction had failed, which is why it was EQUIV-BOUNDED.

Artifacts: `formal/equiv_mut_dead/`, `formal/pc_deep/new/chk_spi_mode0_deadcode.json`.

**Totals: 135/137 killed, 2 survivors, both EQUIV-PROVED (`uart_rx pc10_jmp+1`, `chk_spi_mode0 pc35_jmp+1`) → 135/135 non-equivalent mutants killed. LLM-unique = 0 (strict), unchanged.** With every killable mutant already killed by a non-LLM fact, LLM-unique cannot rise on this mutant set; measuring it further needs a harder mutant set.

## Held-out mutant set v2 (2026-11-10/11)

To get an honest LLM-unique number, a fresh mutant set (`PE_MUTSET=v2`, 9 new operators: `condsw` jump-condition swap, `jmp-1`, `dly-1`, `wpolflip`, `wpin+1`, `lvlflip`, `elvlflip`, `xysw`, `const-1`; **222 mutants**) was checked with the **existing** fact pool only (no fact was written or mined for v2). Protocol (`logs/mutset_v2.sh`): measure first, then let the LLM propose on v2 survivors **before** any new non-LLM facts, then strict recheck at depth 80.

`v2d40` (`tools/deep_cert.py`, depth 40, strict attribution, golden control PASS on all 7 programs, 0 errors):

| program | mutants | killed | killed non-LLM | LLM-unique |
|---|---|---|---|---|
| chk_i2c | 47 | 26 | 21 | **5** |
| chk_spi_mode0 | 53 | 31 | 28 | **3** |
| chk_uart | 25 | 6 | 6 | 0 |
| i2c_master | 57 | 18 | 18 | 0 |
| spi_mode0 | 16 | 8 | 8 | 0 |
| uart_rx | 12 | 4 | 4 | 0 |
| uart_tx | 12 | 5 | 5 | 0 |
| **total** | **222** | **98** | **90** | **8** |

**LLM-unique = 8 (strict)**: in each case the all-facts BMC FAILs on an LLM fact while the non-LLM BMC PASSes the full 40 steps. Mutants: chk_i2c `pc11_condsw`, `pc13_jmp-1`, `pc19_condsw`, `pc19_jmp-1`, `pc22_condsw` (facts `llm_exp1_75/78/83`, `llm_trace_90`); chk_spi_mode0 `pc16_jmp-1`, `pc23_condsw`, `pc23_jmp-1` (`llm_trace_110/111/130`). These LLM facts predate v2, so they were not tuned to these mutants. 124 survivors remain at depth 40 and are **not yet classified** (no equivalence check run on v2), so none of them is counted as equivalent.

`llm_v2` (survivor-guided proposer, qwen2.5-coder-7b, 2 samples) on v2d40 survivors — (snapshot of 2026-11-11; final status in the next section): uart_tx 0, uart_rx 0, spi_mode0 **2 own-kills** (`pc12_condsw` via `ls_pc12_condsw_S3_0_1_2`, `pc14_dly-1` via `ls_pc14_dly_1_S5_0_2_3`), chk_uart 0, chk_i2c 0, chk_spi_mode0 0. Own-kills are provisional until the strict depth-80 recheck (`v2d80l`, chained after llm_v2) confirms no non-LLM fact also kills them at depth 80.

Artifacts: `formal/pc_deep/v2d40/`, `formal/pc_deep/{llm_surv,new}/*_llm_v2.json`, logs `logs/deep_cert_v2d40.log`, `logs/llm_v2.log` (partial snapshot).

## v2 after the strict depth-80 recheck + survivor classification (2026-11-12 runs, packaged 2026-11-13)

`llm_v2` finished 6/7 programs (uart_tx 0, uart_rx 0, spi_mode0 2 own-kills, chk_uart 0, chk_i2c 0, chk_spi_mode0 0 own-kills; 114 facts PROVED on golden). On i2c_master it **crashed** after 32 survivors (the local llama-server dropped the connection, `logs/llm_v2.log`), so no `llm_v2` facts exist for i2c_master.

`v2d80l` (`logs/deep_cert_v2d80l.log`, `formal/pc_deep/v2d80l/`): strict depth-80 recheck of the 124 v2d40 survivors with all facts (incl. `llm_v2`), golden control PASS on all 7 programs, 0 errors: **21 more killed, 8 more LLM-unique**.

Per-mutant merge (`tools/v2_summary.py` → `logs/v2_summary.md`, `formal/pc_deep/v2_merged.json`; it asserts that the v2d80l mutant list is exactly the v2d40 survivors, so nothing is counted twice). `k40` = killed at depth 40, `k80` = killed only in the depth-80 recheck; survivor columns are the miter classes below:

| program | mutants | k40 | k80 | killed | llm_unique | surv | EQUIV-PROVED | EQUIV-BOUNDED | UNKNOWN | DISTINGUISHABLE | NOT-RUN |
|---|---|---|---|---|---|---|---|---|---|---|---|
| uart_tx | 12 | 5 | 2 | 7 | 1 | 5 | 0 | 3 | 0 | 2 | 0 |
| uart_rx | 12 | 4 | 1 | 5 | 1 | 7 | 0 | 7 | 0 | 0 | 0 |
| spi_mode0 | 16 | 8 | 5 | 13 | 2 | 3 | 0 | 0 | 0 | 3 | 0 |
| chk_uart | 25 | 6 | 3 | 9 | 2 | 16 | 0 | 10 | 0 | 6 | 0 |
| chk_i2c | 47 | 26 | 3 | 29 | 5 | 18 | 0 | 5 | 0 | 13 | 0 |
| chk_spi_mode0 | 53 | 31 | 2 | 33 | 5 | 20 | 0 | 2 | 0 | 18 | 0 |
| i2c_master | 57 | 18 | 5 | 23 | 0 | 34 | 0 | 0 | 11 | 23 | 0 |
| **total** | 222 | 98 | 21 | 119 | 16 | 103 | 0 | 27 | 11 | 65 | 0 |

- **Killed: 98 → 119 / 222. LLM-unique (strict): 8 → 16.** Strict means the all-facts BMC FAILs on an LLM fact while the conjunction of all non-LLM facts (scripted, mined, trace, hand, post-set, cfg) PASSes the full depth (40 for the first 8, 80 for the new 8).
- The 8 new LLM-unique kills: uart_tx `pc5_dly-1`, uart_rx `pc3_condsw`, spi_mode0 `pc12_condsw`, `pc14_dly-1`, chk_uart `pc9_dly-1`, `pc14_condsw`, chk_spi_mode0 `pc29_condsw`, `pc29_jmp-1`. **7 come from `llm_v2` facts.** Those facts were proposed while looking at v2 survivors, so they are survivor-guided, not held-out. Only 2 are the target mutant's own kill (spi_mode0 pc12/pc14). The other 5 are cross-kills, where a fact proposed for one survivor kills another. 1 (chk_uart `pc14_condsw`, `llm_exp1_50`) is from a pre-v2 LLM fact, killed at step 79. The first 8 (v2d40) all come from pre-v2 LLM facts. Non-LLM facts were **not** extended for v2 before this measurement, per the held-out protocol.
- **103 survivors**, classified with the observable-output miter (`tools/mutant_equiv_v2.py`, BMC 40 / k-induction 20, `logs/equiv_v2.log`, `logs/equiv_v2_i2c_master.log`, `formal/equiv_mut_v2/results_*.json`):
  - **DISTINGUISHABLE 65**: a real output difference within 40 cycles, so these are real missed bugs (uart_tx 2, spi_mode0 3, chk_uart 6, chk_i2c 13, chk_spi_mode0 18, i2c_master 23).
  - **EQUIV-BOUNDED 27**: no output difference within 40 cycles, but no k-induction proof. These are **not** counted as equivalent or killed and stay in the denominator.
  - **UNKNOWN 11** (i2c_master, BMC timeout at 900 s).
  - **EQUIV-PROVED 0.**
- **Correction (uart_rx):** the first equiv run used the narrow miter, which compares only pins/oe/viol/halted, and it reported 7 uart_rx survivors as EQUIV-PROVED. That miter cannot see uart_rx's result (RX FIFO byte/status, flag). The same narrow miter also "proved" the control `uart_rx pc3_condsw`, which depth-80 BMC kills. With the wider miter (adds FIFO status/data + flag; `formal/equiv_mut_v2w/results_uart_rx_wide.json`), the control is DISTINGUISHABLE (M_fifo, step 21) and all 7 are only **EQUIV-BOUNDED** (BMC 40 PASS, k-induction UNKNOWN on M_fifo/M_rxd). The 7 "proved" results are therefore withdrawn. The other EQUIV-BOUNDED survivors (uart_tx, chk_*) were classified with the narrow miter, so a wider observation could still split some of them.
- Old v1 set unchanged: 135/137, both survivors EQUIV-PROVED.

Next (started 2026-11-13, `logs/llm_v2cex.sh`): `llm_surv.py --eqdir equiv_mut_v2 --only-cls DISTINGUISHABLE --src llm_v2cex`. This targets only the DISTINGUISHABLE v2 survivors and shows the model the golden-vs-mutant miter counterexample (llm_v2 never saw v2 traces, which did not exist yet). It is followed by a strict depth-80 recheck (`v2d80c`, only v2d80l survivors, 5 programs; i2c_master later).

## LLM with counterexample traces (llm_v2cex) and ISA-semantics facts (2026-11-13/14 runs, packaged 2026-11-14)

**llm_v2cex (gap 1, negative result).** The local LLM proposer was run on the 65 DISTINGUISHABLE v2 survivors
of 5 programs (i2c_master left out), and this time each prompt also had the golden-vs-mutant miter
counterexample trace (`logs/llm_v2cex.sh`). Per program (targeted / proposed / invalid / PROVED / own-kills):
spi_mode0 3/16/8/4/0, uart_tx 2/9/7/4/0, chk_uart 6/14/34/3/0, chk_i2c 13/24/79/15/0, chk_spi_mode0 18/58/86/30/0.
That gives 56 new PROVED facts and **0 own-kills**. The strict depth-80 recheck `v2d80c` (62 survivors, all facts)
killed **0/62**. LLM-unique stays **16**. Counterexample traces did not help the 7B model write a property that
separates the golden program from the mutant: its PROVED facts are true of both programs.
Bookkeeping fix: `llm_v2cex` was missing from `deep_cert.LLM`, so in v2d80c its facts were counted as
non-LLM. Nothing was killed, so no number changes, and it is fixed now.

**ISA-semantics facts (gap 2, `tools/isa_mine.py`, src `isa`, NON-LLM).** This is a deterministic template. For each
instruction at pc p of the golden program, it states what the ISA says that instruction does when it executes, using new
previous-cycle operand registers in `deep_cert.AUX` (`f_px f_py f_pin f_plb f_ptxe f_pvv f_pvclr f_psr`):
branch outcome, x/y decrement, wait stall/exit, lb sampling, expect/within violation and no-violation, set
pin/oe/x/y value, and the delay field. 422 candidates, **422/422 PROVED** (BMC 12 + k-induction 4) on the golden
programs, and every golden depth-80 control run PASSes with them. Vacuity control (spi_mode0, negated facts, BMC 12): 16
refuted, 13 not reached within 12 cycles, and 1 vacuous (the delay fact on an always-taken jump). Caveat: these facts
are close to an instruction-level reference model of the program, so their kills are reported separately and
never count toward LLM-unique.

Strict depth-80 recheck of the 103 v2 survivors with all facts including `isa` (`v2d80i`, `logs/isa_v2.sh`),
**PARTIAL (3 of 7 programs done when packaged; the rest are running under nohup)**:

| program | survivors rechecked | killed | by | LLM-unique |
|---|---|---|---|---|
| spi_mode0 | 3 | 3 | isa (dly x3) | 0 |
| uart_tx | 5 | 3 | isa (dly x2, br+xdec on pc6_condsw) | 0 |
| uart_rx | 7 | 4 | isa (dly x2, wait exit/stall, br) | 0 |
| chk_uart, chk_i2c, chk_spi_mode0, i2c_master | 88 | running | | |

v2 so far: **129/222 killed (partial; was 119)**, 93 survivors. The 4 uart_rx kills are on mutants the wide
miter only classed EQUIV-BOUNDED, so they are internal-state detections (dly/branch timing), not pin-level
bugs. LLM-unique is still 16. Those 16 were attributed before the `isa` facts existed, and an `isa` fact may also
catch some of them. A strict re-attribution of those 16 with `isa` in the NON-LLM pool is needed before
the 16 is quoted again.

## v2d80i continued + LLM-unique re-attribution (2026-11-15 run)

`v2d80i` finished two more programs (strict, depth 80, golden control PASS, 0 errors):

| program | survivors rechecked | killed | by | still surviving (miter class) |
|---|---|---|---|---|
| chk_uart | 16 | 8 | isa (wait exit/stall, dly x3, noviol, br, br+xdec) | 8, all EQUIV-BOUNDED |
| chk_i2c | 18 | 17 | isa (wait exit/stall, br, viol) | 1 (`pc28_condsw`), EQUIV-BOUNDED |

Every DISTINGUISHABLE survivor of chk_uart (6) and chk_i2c (13) is now killed; 6 of the kills are on EQUIV-BOUNDED
mutants (internal-state detections). chk_spi_mode0 and i2c_master are still running under nohup (`logs/isa_v2.sh`).

v2 so far: **154/222 killed (partial; was 129)**, 68 survivors, 0 counted as equivalent (none EQUIV-PROVED on v2).

**Re-attribution of the 16 LLM-unique kills** (`logs/reattr16.sh`, `tools/deep_cert.py --only-ids
formal/pc_deep/v2_llm_unique16.json --tag v2reattr`, depth 80, strict, `isa` in the NON-LLM pool), **PARTIAL**:
4 of 16 rechecked so far (uart_tx `pc5_dly-1`, uart_rx `pc3_condsw`, spi_mode0 `pc12_condsw`, `pc14_dly-1`), and
**all 4 are now also killed by a NON-LLM `isa` fact** (same counterexample), so they move from LLM-unique to
LLM-rediscovered. LLM-unique is therefore **at most 12** (was 16); the other 12 (chk_uart 2, chk_spi_mode0 5,
chk_i2c 5) are still being rechecked. The per-instruction ISA template catches branch-condition and delay mutants
directly, which is where the LLM's unique kills came from, so the LLM-unique count is expected to fall further.

## v2 final numbers: re-attribution complete, chk_spi_mode0 done, i2c_master re-running (2026-11-16 run)

**Re-attribution of the 16 LLM-unique kills: complete** (`v2reattr`, depth 80, strict, golden controls PASS, 0 errors).
**All 16/16** are also killed by a NON-LLM fact (same counterexample, mostly an `isa` branch, delay or wait fact). The
strict **LLM-unique count on v2 is 0** (was 16 before the `isa` facts existed, ≤12 after the partial recheck). The LLM facts still
kill all 16 on their own (LLM-rediscovered 16), so the LLM pass found real bugs, but a deterministic per-instruction ISA
template finds the same ones. Against the older non-LLM pool (scripted, trace, mined, hand, without `isa`), the count stays 16.

**v2d80i chk_spi_mode0: complete.** 18/20 survivors killed (all by `isa` facts; LLM-unique 0). The 2 left, `pc35_condsw` and
`pc35_jmp-1`, both change the dead instruction at pc 35. Both are now **EQUIV-PROVED** with the same lockstep miter
k-induction used for v1's `pc35_jmp+1` (M_dead + M_lock, basecase and induction pass). The non-vacuity control
`pc5_condsw` fails M_lock as expected (`formal/equiv_mut_dead/chk_spi_mode0_v2/`).

**v2d80i i2c_master: no result yet.** The Nov 14-16 run ended at 11:49 CST on Nov 16 (rc 0) without writing
`i2c_master.json`, and `deep_cert.py` kept no per-mutant record. That makes the cause unrecoverable (its log was overwritten
when PR #25 was checked out). `deep_cert.py` now checkpoints every mutant to `<tag>/<prog>.partial.jsonl` and resumes from it.
i2c_master (34 survivors) was restarted under nohup on Nov 16 at 21:23 CST (`logs/i2cm_v2d80i.sh`,
`logs/deep_cert_v2d80i_i2cm.log`). The last run took about 13 h.

Per-mutant merge (`tools/v2_final.py` → `formal/pc_deep/v2_final.json`):

| program | mutants | killed | llm_unique | llm_unique_pre_isa | surv | EQUIV-PROVED | EQUIV-BOUNDED | UNKNOWN | DISTINGUISHABLE | pending |
|---|---|---|---|---|---|---|---|---|---|---|
| uart_tx | 12 | 10 | 0 | 1 | 2 | 0 | 2 | 0 | 0 | 0 |
| uart_rx | 12 | 9 | 0 | 1 | 3 | 0 | 3 | 0 | 0 | 0 |
| spi_mode0 | 16 | 16 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 |
| chk_uart | 25 | 17 | 0 | 2 | 8 | 0 | 8 | 0 | 0 | 0 |
| chk_i2c | 47 | 46 | 0 | 5 | 1 | 0 | 1 | 0 | 0 | 0 |
| chk_spi_mode0 | 53 | 51 | 0 | 5 | 2 | 2 | 0 | 0 | 0 | 0 |
| i2c_master | 57 | 23 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 34 |

killed 172/222; killed or EQUIV-PROVED 174/222; kill rate excl. proved-equivalent 172/220; strict LLM-unique 0 (pre-isa 16); PARTIAL: i2c_master v2d80i (0/34 rechecked)

i2c_master is counted with its 23 pre-isa kills and its 34 survivors still pending. Every pending mutant would have to stay
alive for the final numbers to be the ones above, so **≥172/222 killed and ≥174/222 killed-or-EQUIV-PROVED (78 %)**
are lower bounds. Outside i2c_master, all 14 remaining survivors are EQUIV-BOUNDED (no observable divergence within 40
cycles) and 2 are EQUIV-PROVED. No DISTINGUISHABLE survivor is left in the six finished programs.


## Nov 17 run: publish-readiness assessment (decision day)

**i2c_master v2d80i: still no result.** The run restarted on Nov 16 at 21:23 CST passed its golden control (163 s) at 22:32 CST and then
logged nothing more. The box restarted at 08:12 CST on Nov 17, and the process was gone with **0 mutants checkpointed** (no
`formal/pc_deep/v2d80i/i2c_master.partial.jsonl`). It was relaunched on Nov 17 at 21:20 CST under nohup with `--jobs 3` instead of 6,
to reduce memory pressure on the 15 GB box (`logs/i2cm_v2d80i.sh`). No new numbers came out of tonight's run.

Final numbers, with i2c_master's 34 survivors still pending (`tools/v2_final.py`):
- v2: **172/222 killed, plus 2 EQUIV-PROVED = 174/222 (78 %) killed or proved equivalent**. This is a lower bound, because i2c_master can only add kills.
- Strict LLM-unique kills on v2: **0**. The re-attribution is complete (16/16 former LLM-unique kills are also caught by NON-LLM isa facts). The count is 16 against the pre-isa non-LLM pool. On v1 the count is also 0.

| proposed threshold | value | met? |
|---|---|---|
| ≥ 3 reproducible LLM-unique kills (strict) | 0 | **NO** |
| ≥ half of v2 mutants (111/222) killed or EQUIV-PROVED | ≥ 174/222 | **YES** |

i2c_master cannot change either verdict. The LLM-unique count is 0 for all 23 of its earlier kills, and any new i2c_master kills would be checked with isa in the NON-LLM pool.

## Nov 18–19 runs: i2c_master isa recheck, depth-120 recheck, llm_multi, lb-invariant equivalence proofs (2026-11-19 run)

The Nov 18 run stopped mid-way and left its work uncommitted; the background jobs it started finished afterwards
and are merged here (`tools/v2_final.py` → `formal/pc_deep/v2_final.json`).

- **i2c_master v2d80i** (34 survivors, depth 80, all facts incl. `isa`, strict, golden control PASS, 0 errors, ended
  Nov 18 22:28 CST): **30/34 killed, all by NON-LLM facts**, LLM-unique 0. Left: `pc10_condsw`, `pc17_condsw`,
  `pc38_xysw`, `pc55_condsw`.
- **v2d120** (depth 120, 14 EQUIV-BOUNDED survivors, strict, golden controls PASS): uart_tx 2/2, uart_rx 2/3,
  chk_i2c 0/1 killed, all by NON-LLM facts (LLM-unique 0). **chk_uart crashed** with a `TimeoutExpired` (one sby call
  over 7200 s) after 3/8 mutants (`pc16_condsw`, `pc18_condsw` killed; `pc1_condsw` not). The `rc=0` in the progress
  log was the status of `date`, not of the job. `deep_cert.py` now records a timeout as `st=TIMEOUT` (never a kill)
  instead of crashing, with `DC_TIMEOUT` to set the limit. A kill now counts as LLM-unique only if the NON-LLM BMC
  finished with PASS. A TIMEOUT or ERROR there leaves the attribution undecided.
- **Lockstep equivalence with a state invariant** (`tools/equiv_lbdead.py`, `formal/equiv_mut_dead/v2_lb/`). This uses a
  full-state lockstep miter: every flip-flop of both cores is exposed and asserted equal in every cycle, plus a
  case invariant on the golden core. k-induction runs at k=12 with yices. A `condsw` mutant (`jmp top` → `jmp lb top`)
  is equivalent when `lb` is provably 1 at that pc, because an earlier `wait 1 PIN` sets it and nothing in between
  writes it. **EQUIV-PROVED** (basecase and induction pass; all re-run on Nov 19 with the same result):
  uart_rx `pc10_condsw`, chk_uart `pc1_condsw`, `pc21_condsw`, chk_i2c `pc28_condsw`, i2c_master `pc10_condsw`,
  `pc17_condsw`, and `pc55_condsw` (new on Nov 19). Controls fail as expected: chk_uart `pc18_condsw` with the opposite
  invariant, and the killed i2c_master `pc4_condsw`.
- **i2c_master `pc38_xysw` EQUIV-PROVED (Nov 19).** The mutation is `set y 0` → `set x 0` at pc 38. The invariant is
  `y <= 1 && (pc == 37 || 39 <= pc <= 48 || y == 0)`: y is set to 1 only at pc 36, which jumps over pc 38, and
  pc 48 `jmp y--` returns it to 0 (y-- saturates at 0), so the golden write at pc 38 is a no-op. The **relaxed** lockstep
  lets only `x`/`f_x` differ, and only while pc ∈ {39, 40, 41}: pc 41 `set x 7` overwrites x, and pc 39–40 (`set oe`)
  do not read it. Every other flip-flop stays locked in every cycle. Basecase and induction pass. Control: the killed
  `pc36_xysw` (`set y 1` → `set x 1`) under the same invariant and relaxation **fails** M_lock (basecase, step 10).
- **llm_multi** (`tools/llm_multi.py`, local 7B, multi-instruction / frame / ordering prompts, 16 targets in 5
  programs; 176 proposals, 69 PROVED on golden). One provisional own-kill: i2c_master **`pc52_wpolflip`** by
  `lm_pc52_wpolflip_M3_1_5_value_carried` = `!(c_pc == 53) || c_lb == 1`. **Strict check (Nov 19,
  `tools/repro_own_kill.py`, `formal/pc_deep/repro_nov19/i2c_master_pc52_wpolflip.json`):** re-proved on golden
  (PROVED). It is non-vacuous: pc 53 exists in the 56-instruction program. A depth-80 BMC with only that fact reproduces
  the kill (FAIL at step 74). But the NON-LLM `isa_pc52_wexit` / `isa_pc52_wstall` facts kill the same mutant on the same
  step-74 trace (v2d80i), so it is **LLM-rediscovered, not LLM-unique**. llm_multi picked it as a target only because
  i2c_master's isa recheck had not finished when llm_multi started. The other 15 targets gave 0 own-kills.
- **v2d92** (started Nov 19 21:27 CST under nohup, `logs/v2d92.sh`, `logs/deep_cert_v2d92.log`) rechecks the last 4
  chk_uart survivors at depth 92 with a 6 h per-BMC timeout. Still running when this was written: **PARTIAL**.

Per-mutant merge (Nov 19, 21:45 CST):

| program | mutants | killed | llm_unique | llm_unique_pre_isa | surv | EQUIV-PROVED | EQUIV-BOUNDED | UNKNOWN | DISTINGUISHABLE | pending |
|---|---|---|---|---|---|---|---|---|---|---|
| uart_tx | 12 | 12 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| uart_rx | 12 | 11 | 0 | 1 | 1 | 1 | 0 | 0 | 0 | 0 |
| spi_mode0 | 16 | 16 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 |
| chk_uart | 25 | 19 | 0 | 2 | 6 | 2 | 4 | 0 | 0 | 0 |
| chk_i2c | 47 | 46 | 0 | 5 | 1 | 1 | 0 | 0 | 0 | 0 |
| chk_spi_mode0 | 53 | 51 | 0 | 5 | 2 | 2 | 0 | 0 | 0 | 0 |
| i2c_master | 57 | 53 | 0 | 0 | 4 | 4 | 0 | 0 | 0 | 0 |
| **total** | 222 | 208 | 0 | 16 | 14 | 10 | 4 | 0 | 0 | 0 |

killed 208/222; killed or EQUIV-PROVED **218/222 (98 %)**; kill rate excl. proved-equivalent 208/212; strict LLM-unique **0**.
The 4 survivors not proved equivalent, all chk_uart and all EQUIV-BOUNDED, are `pc2_elvlflip`, `pc3_elvlflip`,
`pc15_elvlflip` and `pc16_jmp-1`. They act at t=76–77 of a UART frame (stop-bit checks), so they are probably
distinguishable just past depth 80. That is why v2d92 is running.

| threshold | value | met? |
|---|---|---|
| ≥ 3 reproducible strict LLM-unique kills | 0 (1 reproducible LLM own-kill, but also NON-LLM) | **NO** |
| ≥ half of v2 (111/222) killed or EQUIV-PROVED | 218/222 | **YES** |
