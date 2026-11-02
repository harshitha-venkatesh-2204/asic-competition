# Combined certificate: scripted + trace + LLM (2026-11-02, PARTIAL)

`tools/combined_cert.py` pools every PROVED fact from the scripted certificate (formal/pc), exp3 trace facts (formal/pc_trace), LLM exp1 (formal/pc_llm/exp1) and LLM+trace exp5 (formal/pc_trace_llm), dedups them by expression, re-proves them together on the golden program (all re-proved), then checks **every** program mutant against all of them at one uniform BMC depth 12. This removes the depth caveat in TRACE_PROPS.md (old deep kills used depth T+4).

Status: run in progress when this was committed (i2c_master at 27/49 mutants). Results in formal/pc_combined/, log logs/combined_cert.log.

| program | facts (scripted/trace/llm1/llm-trace) | mutants | scripted-only kills @12 | combined kills @12 |
|---|---|---|---|---|
| uart_tx | 28 (16/2/7/3) | 7 | 2 | 2 |
| uart_rx | 21 (17/0/4/0) | 6 | 2 | 2 |
| spi_mode0 | 32 (17/5/5/5) | 10 | 6 | 6 |
| chk_uart | 56 (20/29/3/4) | 16 | 5 | 5 |
| chk_i2c | 108 (21/54/10/23) | 21 | 3 | **4** (+pc2_code, trace fact) |
| chk_spi_mode0 | 142 (19/83/1/39) | 28 | 3 | 3 |
| i2c_master (partial, 27/49) | 114 (15/47/12/40) | 27 done | 7 | 7 |
| **total so far** | | 115/137 | 28 | **29** |

Finding: at a uniform depth 12, pooling 4 proposers (501 proved facts) adds exactly one kill over the scripted certificate. The 12 extra "deep" kills from exp3 need a deeper BMC, not more facts. LLM facts add 0 unique kills. Single-state pc-conditioned invariants are saturated; temporal/cycle-budget properties are the next step.
