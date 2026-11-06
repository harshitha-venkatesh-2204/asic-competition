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
