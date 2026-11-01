# AI-driven property proposal (local LLM) - Direction 3

**AI proposes, formal verification checks.** `tools/pcasm_llm_propose.py` replaces the scripted proposer of
`tools/pcprove.py` with a locally run open-source LLM. It uses the SAME proof harness (`pcprove.prove_all`: real
`pe_core` RTL + program ROM, BMC depth 12 then k-induction k=4, yices) and the SAME program mutants (`pcprove.mutants`).

## Setup (local only)
- Hardware: 8 vCPU Intel Xeon (Sapphire Rapids class, AVX-512/AMX), 16 GB RAM, no GPU, no swap, 102 GB free disk.
- Runtime: llama.cpp release b12024, prebuilt CPU tarball (`llama-b12024-bin-ubuntu-x64.tar.gz`), no root, in `/home/box/llm`.
  `llama-server` binds **127.0.0.1** only; no API key, no account, no cloud call. Nothing but the firmware source leaves
  the Python process, and it only goes to the loopback server.
- Models (Apache-2.0, from Hugging Face, no sign-up):
  - **Qwen2.5-Coder-7B-Instruct Q4_K_M** (4.68 GB GGUF): the main run. About 5-6 tok/s on 4 threads.
  - Qwen2.5-Coder-3B-Instruct Q4_K_M (2.10 GB GGUF): a second model. About 12 tok/s.
  - Why: code-tuned, fits in RAM next to sby, permissive licence. Bigger models (14B+) don't fit beside the provers.
- Gotcha: with the default mmap the model pages were evicted under memory pressure and decoding fell to 0.25 tok/s.
  `-lm none` (load into RAM) gave 12 tok/s (48x faster).

## Pipeline
1. Prompt (saved per program in `formal/pc_llm/<model>/<prog>/prompt.txt`): the signal vocabulary, program source,
   assembled listing with pc numbers, pin names, and rules (pc range, no template enumeration, max 20). The model must answer with a JSON array `{id, expr, why}`.
2. Parse + validate: identifier whitelist, operator whitelist, balanced parens, constant bit-selects in range. Duplicates are dropped.
3. Prove each one with the pcprove harness: PROVED / REFUTED (counterexample) / BOUNDED (BMC ok, induction inconclusive) / ERROR.
4. Extra filters that the scripted proposer never needed:
   - **VACUOUS**: a PROVED `!(A) || B` where `!(A)` is itself provable, so A is unreachable.
   - **TAUTOLOGY**: a PROVED expr that holds for all signal values with no design at all (checked by sby on a free-input module), e.g. `c_x >= 0`.
   Only the remaining PROVED properties are accepted.
5. `--mutants`: the accepted set is re-checked on every program mutant. A mutant is killed if any property is refuted.
Raw responses, prompts, per-property status and mutant results: `formal/pc_llm/<model>[_tag]/<prog>/report.json`.

## Results (7 programs: uart_tx, uart_rx, chk_uart, i2c_master, chk_i2c, spi_mode0, chk_spi_mode0)
| proposer | proposed | valid (syntax) | PROVED (accepted) | refuted (cex) | bounded (induction inconclusive) | vacuous | tautology | error/timeout | mutants killed | LLM gen time |
|---|---|---|---|---|---|---|---|---|---|---|
| scripted (rule-based) | 129 | 129 | 125 | 0 | 4 | n/a | n/a | 0 | 31/137 = 23% | 0 s |
| LLM qwen2.5-coder-7b-instruct-q4_k_m (7 progs) | 131 | 94 | 40 | 24 | 14 | 2 | 14 | 0 | 4/137 = 3% (union with scripted 31/137; 0 killed only by LLM) | 1732 s |
| LLM qwen2.5-coder-3b-instruct-q4_k_m (7 progs) | 137 | 54 | 9 | 38 | 5 | 0 | 2 | 0 | 1/137 = 1% (union with scripted 31/137; 0 killed only by LLM) | 719 s |
| LLM qwen2.5-coder-7b-instruct-q4_k_m_s3 (1 progs) | 56 | 39 | 11 | 25 | 2 | 0 | 1 | 0 | 0/7 = 0% (union with scripted 2/7; 0 killed only by LLM) | 1058 s |

Per program (PROVED/proposed, mutants killed):
| program | scripted | qwen2.5-coder-7b-instruct-q4_k_m | qwen2.5-coder-3b-instruct-q4_k_m | qwen2.5-coder-7b-instruct-q4_k_m_s3 |
|---|---|---|---|---|
| uart_tx | 16/17, 2/7 | 5/19, 1/7 | 5/20, 1/7 | 11/56, 0/7 |
| uart_rx | 17/17, 2/6 | 4/19, 0/6 | 1/19, 0/6 | - |
| chk_uart | 20/20, 5/16 | 2/18, 0/16 | 0/16, 0/0 (none accepted) | - |
| i2c_master | 15/17, 10/49 | 3/19, 0/49 | 3/19, 0/49 | - |
| chk_i2c | 21/21, 3/21 | 13/19, 0/21 | 0/27, 0/0 (none accepted) | - |
| spi_mode0 | 17/18, 6/10 | 9/19, 3/10 | 0/16, 0/0 (none accepted) | - |
| chk_spi_mode0 | 19/19, 3/28 | 4/18, 0/28 | 0/20, 0/0 (none accepted) | - |

"valid" means it passed the syntax validator after de-duplication. There were no sby timeouts or errors in any run. The `_s3` row is 3 samples at temperature 0.7.
It was run on uart_tx only (about 18 min of generation per program on this CPU) and then stopped.

Fairness note on the baseline: 19 of the scripted 31 kills involve `cert_state_space` (`f_ref`). That is the
tool-derived reachable-state set of the original program, not a "guessed" property. Without it, 9 of those kills disappear (22/137 = 16 %).
The scripted baseline numbers come from the committed `formal/pc/<prog>/certificate.json` (they were not re-run, so the baseline certificates are not overwritten).
The LLM runs use the identical harness and mutant generator by importing pcprove.

## What the LLM got right (PROVED, not in the scripted set)
- spi_mode0: `!((c_pc >= 5 && c_pc <= 14) && (c_oe[5] == 0))`: CS is driven during the transfer. Together with two
  other oe-relationship properties it killed the 3 `set oe on the wrong pin` mutants (pc2/pc3/pc4_oe_pin+1).
- uart_tx: `!((c_pc == 1 && c_dly == 6) || (c_pc == 2)) || c_oe[0] == 1`: TX is enabled from the loop top on. It killed pc1_oe_pin+1.
- uart_tx: `!((c_pc == 3 && c_dly == 6) || (c_pc == 7 && c_dly == 6)) || c_out[0] == 1`: a pc+delay-timed pin level
  (a cycle-level fact the script does not generate).
- chk_i2c: `!((c_oe[7] == 1 && c_out[7] == 0) || (c_oe[6] == 1 && c_out[6] == 0))`: the checker never pulls SCL/SDA low.
  This is a useful listen-only safety fact.
- i2c_master: `!c_halted || (c_pc == 56 && c_dly == 0)`: halt only at the final instruction.

## Nonsense the proofs correctly rejected
- uart_tx: `... || (c_out[0] == (c_x & 1))` (the TX bit equals the counter LSB): REFUTED/BOUNDED. It confuses the loop counter with the shift register.
- chk_uart: `(c_pc == 13) || !(c_lb != c_out[1])`: REFUTED. It reasons about the output of a pin the program only reads.
- uart_tx: `!(...) || !txf`: "TX FIFO never full": REFUTED. The host can fill it.
- chk_spi_mode0: `!((c_pc >= 4) && (c_oe[5] != 0)) || ...`: VACUOUS (unreachable antecedent).
- 14 tautologies (`c_x >= 0`, `fz_cnt >= 0`, `viol_code < 64`) proved but rejected by the tautology filter.
- The 3B model repeated one template 14x (uart_tx) or proposed only refutable facts (chk_*, spi: 0 accepted).
- Before prompt v2 the 3B model enumerated `c_pc == 9..37` on a 9-instruction program. Those properties were "PROVED" only vacuously,
  which is why the vacuity filter exists.

## Verdict (honest)
- Pipeline works end to end, fully local. The formal back end is the arbiter: 24 + 38 refuted, 14 + 2 tautologies and 2 vacuous proposals
  were rejected automatically. No false property was accepted.
- **The local LLM is clearly weaker than the scripted proposer** on this task: acceptance 40/131 (31 %) vs 125/129 (97 %), and mutant
  kill rate 4/137 (3 %) vs 31/137 (23 %). It killed no mutant that the script missed (union = 31/137).
  Its value is diversity, not strength: it produced timing/relational properties (pc+delay → pin level) the script does not.
- Prompt tuning (v1→v2) mattered more than model size: the 3B model went from 37 repetitive, mostly vacuous properties to fewer, distinct ones. 7B beat 3B on
  acceptance (40 vs 9) and kills (4 vs 1).

## To make it stronger, still local
- Feed counterexamples back (CEGIS loop): re-prompt with the refuted property + trace.
- Give the model the scripted certificate and ask for *additional* properties (hybrid). Ask it for functional facts
  (pc→expected pin level per cycle) that target the surviving jmp+1/const+1 mutants.
- More samples per program with temperature diversity (needs more CPU time: ~18 min/program for 3 samples at 7B).
- Larger local model (Qwen2.5-Coder-14B/32B) on a GPU box or with more RAM; grammar-constrained JSON output (llama.cpp `--grammar`).

## Reproduce
```
# one-time (no root): llama.cpp CPU build + models
mkdir -p ~/llm && cd ~/llm
curl -fsSLO https://github.com/ggml-org/llama.cpp/releases/download/b12024/llama-b12024-bin-ubuntu-x64.tar.gz && tar xzf llama-b12024-bin-ubuntu-x64.tar.gz
curl -fsSL -o qwen2.5-coder-7b-instruct-q4_k_m.gguf https://huggingface.co/bartowski/Qwen2.5-Coder-7B-Instruct-GGUF/resolve/main/Qwen2.5-Coder-7B-Instruct-Q4_K_M.gguf
curl -fsSL -o qwen2.5-coder-3b-instruct-q4_k_m.gguf https://huggingface.co/Qwen/Qwen2.5-Coder-3B-Instruct-GGUF/resolve/main/qwen2.5-coder-3b-instruct-q4_k_m.gguf
# runs (temperature 0.2, seed 1234, max 20 props, 4 threads; the server is started/stopped by the tool on 127.0.0.1:8089)
cd /workspace/asic-competition
nohup tools/run_llm_pcf.sh > logs/llm_7b.log 2>&1 &
nohup tools/run_llm_pcf.sh ~/llm/qwen2.5-coder-3b-instruct-q4_k_m.gguf > logs/llm_3b.log 2>&1 &   # after the first finishes (shared mutant dirs)
python3 tools/llm_pcf_compare.py qwen2.5-coder-7b-instruct-q4_k_m qwen2.5-coder-3b-instruct-q4_k_m
```
The exact prompt is the `PROMPT`/`SIGNALS` template in `tools/pcasm_llm_propose.py`. The filled prompt and raw response per program are in `formal/pc_llm/`.
LLM output is sampled. Even at fixed seed and temperature, the numbers can vary with llama.cpp version and thread count.

## v2 (Nov 1 2026): grammar, few-shot, multi-sample, counterexample repair, targeted mode

`tools/pcasm_llm_v2.py` uses the same harness, the same 7 programs and the same 137 mutants as before. It runs entirely locally on llama.cpp with the 7B Q4_K_M model at `-t 8`. Proof work is done in `formal/pc/<prog>_llmv2*`, so the baseline certificates are untouched. The machine-readable results are in `formal/pc_llm/v2_7b*/<prog>/report.json`, and the comparison table is in `logs/llm_v2_compare.md` (produced by `tools/llm_v2_compare.py v2_7b v2_7b_tgt`).

| proposer | proposed | valid | PROVED | refuted | bounded | vacuous+taut | mutants killed | LLM gen time |
|---|---|---|---|---|---|---|---|---|
| scripted (rule-based) - baseline | 129 | 129 | 125 | 0 | 4 | n/a | 31/137 = 23% | 0 s |
| scripted without `f_ref` (the whole-state-space certificate the LLM cannot name) | - | - | - | - | - | - | 22/137 = 16% | 0 s |
| LLM v1 7B (before) | 131 | 94 | 40 | 24 | 14 | 16 | 4/137 = 3% | 1732 s |
| LLM v2 7B: sample 0 only (grammar + few-shot, T=0.2) | 103 | 103 | 65 | 8 | 30 | 0 | 11/137 = 8% |  |
| LLM v2 7B: all samples, no repair | 305 | 243 | 128 | 35 | 78 | 2 | 16/137 = 12% |  |
| LLM v2 7B: all samples + cex repair (full v2) | 393 | 287 | 130 | 62 | 93 | 2 | 16/137 = 12% | 2145 s (whole run) |
| **hybrid: scripted ∪ LLM v2** | - | - | - | - | - | - | 32/137 = 23% |  |
| LLM v2 targeted (sees scripted cert + survivors): sample 0 only (grammar + few-shot, T=0.2) | 103 | 93 | 17 | 18 | 51 | 7 | 1/137 = 1% |  |
| LLM v2 targeted (sees scripted cert + survivors): all samples, no repair | 206 | 182 | 27 | 42 | 100 | 13 | 1/137 = 1% |  |
| LLM v2 targeted (sees scripted cert + survivors): all samples + cex repair (full v2) | 277 | 231 | 27 | 89 | 102 | 13 | 1/137 = 1% | 1567 s (whole run) |
| **hybrid: scripted ∪ LLM v2 ∪ targeted** | - | - | - | - | - | - | 32/137 = 23% |  |

**What worked**
- The GBNF grammar, the ISA cheat sheet (with the corrected delay timing) and the held-out few-shot examples raised the number of PROVED properties from 40 to 65 on sample 0 alone. Every sample-0 output also parsed under the grammar.
- Mutant kills rose from 4/137 to 11/137.
- Running 3 samples with dedupe raised this to 128 PROVED and 16/137 kills, which is 4× v1.
- `-t 8` cut each sample to about 60 s, against about 240 s in v1.

**What didn't work**
- *Counterexample repair* added 88 proposals but only 2 more PROVED properties and **0 extra kills**. The 7B model mostly reworded the refuted properties.
- The *targeted proposer* was shown the scripted certificate and the surviving mutants. It did **worse**: 27 PROVED, 1/137 killed. The model copied the certificate (most of its outputs were deduped) or asserted that the mutated behaviour itself held, and those properties were refuted.

**Hybrid result.** Scripted ∪ LLM is **32/137**, against 31/137 for scripted alone. The LLM's only new kill is i2c_master `pc11_jmp+1`.

**Runtime.** About 2.0 h of CPU across both runs: v2 took 2145 s of generation and targeted took 1567 s, with the rest spent on proofs and mutant checks.

**Remaining gaps**
- The scripted proposer's kill power rests on `f_ref` (the whole-state-space certificate). Without it, scripted kills 22/137, so the LLM's 16 is closer to that figure but still below it.
- A larger local model, and repair that feeds back mutant results rather than cex results, are still untested.
- The scripted proposer remains the headline result. The LLM is a supplementary proposer, and the formal check is what makes either one trustworthy. Publish: **NO-GO**.
