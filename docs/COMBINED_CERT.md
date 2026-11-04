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
