# Local-LLM Direction 3 progress
- DONE: llama.cpp b12024 CPU in /home/box/llm; Qwen2.5-Coder 3B & 7B Q4_K_M GGUFs downloaded.
- DONE: tools/pcasm_llm_propose.py, tools/run_llm_pcf.sh, tools/llm_pcf_compare.py.
- DONE runs: 7B (7 progs+mutants), 3B (7 progs+mutants), 7B 3-sample temp0.7 (uart_tx only; stopped, too slow ~18 min/prog).
- Table: logs/llm_compare.md. NEXT: docs (pcasm_llm_results.md, README, VERIFICATION, MONITOR_FUZZ_PCF, JANE_STREET, PLAN).
- DONE: docs updated (README, VERIFICATION, MONITOR_FUZZ_PCF, JANE_STREET, PLAN, pcasm_llm_results.md). Task complete.

## 2026-11-01 v2 (performance push)
- DONE: tools/pcasm_llm_v2.py (grammar, held-out few-shot, ISA sheet, 3 samples, cex repair, --targeted). Smoke uart_tx: 13/15 proved, 8 tok/s at -t 8 (v1 ran -t 4).
- RUNNING: v2_7b full run (7 progs, 3 samples, 2 repair rounds, mutants) -> logs/llm_v2_7b.log
- 09:20 CST: v2_7b run alive (resumable; programs with report.json are skipped). Done: uart_tx 18/21 proved 2/7 killed, uart_rx 19/39 1/6, chk_uart 16/58 3/16. Repair adds little (2 proved of 20 on chk_uart).
- NEXT: targeted run (--targeted, tag v2_7b_tgt), then tools/llm_v2_compare.py v2_7b v2_7b_tgt > logs/llm_v2_compare.md, then docs.
- 10:08 CST: resumed; checking v2_7b completion
- queued targeted run v2_7b_tgt (2 samples, 1 repair round) after v2_7b -> logs/llm_v2_7b_tgt.log
- 10:57 CST: resumed after interrupt; tgt run status check
- 11:05 CST: v2 + targeted measured & committed; docs updated. v2 16/137, hybrid 32/137; repair +0, targeted 1/137. No new long run started. Chunk end.
- 12:08 CST: private remote live; PR #1 (mutant gap report) merged at f8475fb. Next queued: survivor-mutant feedback experiment (logs/llm_exp1.sh).
- 12:07 CST exp1 START
- 12:07 CST: exp1 script committed on exp/llm-survivor-feedback; smoke OK (~45 s/mutant); full run launched (42 mutants, ~35 min)
- 12:31 CST exp1 END (exit 0) -> formal/pc_llm/exp1/summary.json
- 12:32 CST: exp1 done: 37 survivors targeted, 148 props, 48 proved, 0 kills (hybrid stays 32/137). Next: survivor equivalence triage.
- 12:37 CST exp2 (mutant equivalence) START

- 13:27 CST: exp2 interim 38/106 lines; interim PR with docs/MUTANT_EQUIV.md; final PR after COUNTS.
- 14:21 CST: exp2 at 104/106 lines; finisher logs/llm_exp2_finish.sh (pid 2251886) regenerates report on COUNTS. Then: branch verif/mutant-equiv-final, commit results.json+log+docs, PR, merge.
- 14:30 CST exp2 END -> formal/equiv_mut/results.json
- 14:30 CST: exp2 DONE; MUTANT_EQUIV.md regenerated (finisher)
- 14:31 CST: exp2 final COUNTS 67 dist / 4 proved / 14 bounded / 20 unknown; final PR.
- 14:34 CST: PR #6 merged. NEXT: distinguishable-targeted property gen from trace.vcd hints (not started).
- 14:36 CST: exp3 START (tools/trace_props.py)
- 14:41 CST: exp3 START (tools/trace_props.py)
