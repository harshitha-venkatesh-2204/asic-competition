# Research history (moved out of the README on 2026-11-20)

The README is now a short judge-facing write-up. This page keeps the earlier README sections
verbatim, so nothing is lost: the original verification table (2026-11-01), the monitor/fuzzer/
proof-carrying-firmware notes, the local-LLM property-proposal history and the NumGate connection.
The current numbers are in the README and `PLAN.md`.

## Verification at a glance (README table as of 2026-11-09)
Full report: [`docs/VERIFICATION.md`](VERIFICATION.md). Skeptical self-review: [`docs/COMPETITIVE_REVIEW.md`](COMPETITIVE_REVIEW.md).

| check | result (2026-11-01) |
|---|---|
| cocotb RTL: engine, firmware, host, watchdog, I2C multi-master | **23/23 PASS** (incl. fuzz fault kinds vs golden model) |
| cocotb RTL: USB (FS/LS enum, errors, 200 random OUT, chapter-9, bus robustness, D+/D- skew + clock drift, clean-edge resync at ±2 % drift, SYNC acceptance) | **9/9 PASS** |
| cocotb RTL: protocol monitor + fuzzer closed loop | **14/14 PASS**; the intermittent failure was a test-bench bug, fixed; 63/63 random seeds pass (VERIFICATION §9) |
| `demo/tt_demo.py` run unmodified against the RTL (UART hello + USB enumeration) | **1/1 PASS** |
| gate-level sim on the yosys netlist with IHP sg13g2 cells | **test 22/22 (+1 RTL-only skip), usb 9/9, monitor 14/14, demo 1/1 PASS** (2026-11-01 netlist) |
| formal: core, FIFO | proven (k-induction) |
| formal: FUZZ with P=0 is output-identical to the unfuzzed core (any 64-word program) | **unbounded PASS** (ABC PDR, 337 s); vacuity check without the P=0 assumption FAILs as expected |
| formal: UART 8E1, SPI modes 0–3, I2C firmware running on the real core | **unbounded PASS**, covers PASS |
| formal: USB device FSM invariants D1–D15 (`usb_dev`; D12/D13 prove the coverage-excluded bits constant, D14 bus turnaround, D15 every data packet carries a CRC16) | **unbounded PASS** (ABC PDR, 21 s) |
| formal: watchdog W1–W4 (never early, never missed, off when 0, sticky bit only by a fire) | **unbounded PASS** (k-induction); found and fixed a missed-fire bug |
| formal: USB tx→rx loopback, full speed | **complete for 0–2 byte payloads**; 8-byte bounded to step 244 of 562 (run before the 2026-10-30 receiver fix, not repeated); low speed not formal |
| coverage (Verilator, line / toggle) | **100 % / 100 %** (304/304, 2404/2404, all 4 test modules merged; only the unreachable opcode `default` is excluded) |
| USB seeded errors | **23/24 killed** (M24 added 2026-10-30 for the skew bug); the survivor (M09) is argued equivalent |
| USB automated operator mutation (`tools/mutate_usb_auto.py`, 509 mutants of usb_phy.v + usb_dev.v) | **488/509 killed (95.9 %)**; of the 21 survivors 4 are formally PROVEN equivalent (Yosys equiv_induct), 2 are unreachable by the D15 proof, 12 are argued equivalent, 3 are ±1-clock timing changes inside spec tolerance (`docs/usb_mutants_auto_triage.md`) |
| GDS / signoff (TT `tt-gds-action`, IHP sg13cmos5l, 6x4, CI run 41570586430, 2026-11-02 config) | **gds PASS, precheck PASS (0 errors), post-PnR GL PASS**; DRC 0, LVS clean, antenna 0, **0 max-cap / 0 max-slew violations** (119 max-fanout warnings) (`docs/GDS_SIGNOFF.md`) |
| area (post-route) | 13,233 std cells (3,615 hold buffers), **27.3 % utilization** of the 6x4 core |
| timing (OpenROAD STA, all corners) | 20.8 ns clock: setup WNS **+6.62 ns**, hold WNS **+0.27 ns** (fast corner), 0 violations |

GDS, precheck and post-PnR GL last ran green in the Tiny Tapeout GitHub Action on 2026-11-09 (6x4). The RTL has not
changed since 2026-11-02. There has been no hardware or FPGA run.


## Novelty: monitor, fuzzer, proof-carrying firmware (2026-10-31)
ProtoEmu can also *check* a bus and not just emulate it:
- **Monitor mode.** Pins are forced high-Z, which is proven formally. CHK instructions (EXPECT/WITHIN/VIOL) latch the first violation's code, PC and timestamp. Checker firmware covers UART, I2C and SPI modes 0–3. 21/23 checker mutants are killed.
- **FUZZ.** Seeded, reproducible bit-flip injection with an exact fault counter, proven formally. The rate test lands within 1σ of the expected count. In the closed loop the monitor caught every corrupted frame.
- **Proof-carrying firmware.** `tools/pcprove.py`, with a scripted proposer (no LLM), proved 125 of 129 proposed properties. Those properties killed 23 % of program mutants.

### AI-driven property proposal (local LLM)
Local-LLM proposer (Qwen2.5-Coder-7B Q4_K_M through llama.cpp on CPU, bound to 127.0.0.1 only, no API, key or cloud): `tools/pcasm_llm_propose.py`, same harness and mutants as pcprove. On the same 7 programs it made 131 proposals. 94 passed the syntax check, 40 were PROVED, 24 were refuted with a counterexample, 14 were BOUNDED, 14 were rejected as tautologies and 2 as vacuous, with 0 timeouts. Accepted properties killed **4/137 (3 %)** of mutants, against 31/137 (23 %) for the scripted proposer, and none that the script missed. The 3B model did worse: 9 accepted, 1/137 killed. Formal rejected every false proposal. The LLM is weaker than the script but adds timing/relational properties. **v2 (grammar, few-shot, 3 samples, cex repair):** 130 PROVED of 287 valid, and **16/137 (12 %)** mutants killed. Scripted ∪ LLM kills 32/137, with one new kill. Counterexample repair and the targeted proposer did not add kills. Details and reproduction are in `docs/pcasm_llm_results.md`.

Area cost: +717 cells (+6.5 %, 162 k µm²), still about 29 % of 6x4. Details are in [`docs/MONITOR_FUZZ_PCF.md`](MONITOR_FUZZ_PCF.md).

## Connection to NumGate (preprint)
ProtoEmu's verification method comes from the author's own preprint, [NumGate](../paper/NumGate_Harshitha_Venkatesh.pdf):
*When the Checker Is Noisier Than the Model: Measuring Number Faithfulness in LLM-Written Business Notes* (H. Venkatesh, 2026).
The code is at [github.com/harshitha-venkatesh-2204/NumGate](https://github.com/harshitha-venkatesh-2204/NumGate), and the citation is in [CITATION.cff](../CITATION.cff).
NumGate checks the numbers in LLM-written business notes, not hardware. What carries over is its method, which is that an AI writes something, a mechanical checker gates it, and the checker itself is measured.

| NumGate idea | ProtoEmu counterpart |
|---|---|
| Seed realistic errors and measure what the checker catches | `tools/mutate_usb.py` puts 24 plausible LLM-style RTL errors through the USB tests and kills 23 (the survivor, M09, is equivalent). Results: [docs/AI_USB.md](AI_USB.md). |
| A rule-based gate checks every claim against a source of truth | The on-chip monitor/checker mode is "NumGate in silicon" (Direction 1). It checks live bus traffic against the protocol. See [docs/MONITOR_FUZZ_PCF.md](MONITOR_FUZZ_PCF.md). |
| The model proposes and the checker decides | In Direction 3, proposers suggest firmware properties and SymbiYosys proves or rejects each one. See [docs/pcasm_llm_results.md](pcasm_llm_results.md). |
| Report the checker's own precision, not just raw rates | Every proposer is scored by accepted proofs **and** by mutants killed, not by proposal count. |

To be clear about the Direction 3 result, the **scripted proposer outperforms the local LLM**. It gets 125/129 properties accepted and kills 31/137 mutants (23%).
The 7B LLM gets 40/131 accepted and kills 4/137 (3%). The LLM is an honest baseline, not the headline. v2 raises it to 16/137, and the hybrid reaches 32/137. A final combined certificate (all 501 scripted, trace and LLM facts re-proved together, every mutant checked at one depth of 12) confirms 32/137 vs 31/137 scripted-only; the one extra kill comes from a trace-mined fact, and LLM facts add 0 unique kills at depth 12 ([docs/COMBINED_CERT.md](COMBINED_CERT.md)). A deeper certificate at BMC depth 80 with a CFG-edge fact reaches **123/137**; rechecking survivors with survivor-guided LLM, hand and mined post-set facts, then BMC depth 100, reaches **135/137** (2 survivors, both now proved equivalent by k-induction, so 135/135 non-equivalent mutants are killed). Under strict attribution **LLM-unique kills = 0**: the LLM facts rediscover 6 kills, but a non-LLM fact also catches each one. 33 of the kills are internal-state detections on mutants with no pin divergence within 30 cycles. All DISTINGUISHABLE mutants are dead. See [docs/DEEP_CERT.md](DEEP_CERT.md). On a **held-out mutant set v2** (222 mutants from 9 new operators, checked with the existing facts at depth 40, none tuned to v2): **98/222 killed at depth 40, LLM-unique = 8 (strict)**. After a survivor-guided LLM pass and a strict depth-80 recheck: **119/222 killed, LLM-unique = 16 (strict)**. Of the 103 survivors, 65 are DISTINGUISHABLE (real missed bugs), 27 EQUIV-BOUNDED, 11 UNKNOWN, 0 EQUIV-PROVED. None is counted as equivalent ([docs/COMBINED_CERT.md](COMBINED_CERT.md)). Giving the LLM the miter counterexample traces (llm_v2cex) added 0 kills. Deterministic per-instruction **ISA-semantics facts** (422/422 proved, NON-LLM), a depth-120 recheck and lockstep k-induction equivalence proofs (state invariants, controls fail as expected) bring v2 to **208/222 killed, plus 10 EQUIV-PROVED = 218/222 (98 %)** (Nov 19). The 4 survivors left are EQUIV-BOUNDED chk_uart stop-bit mutants, now being rechecked at depth 92. A multi-instruction LLM pass (llm_multi) found 1 reproducible own-kill, but the NON-LLM isa facts kill that mutant too. The re-attribution is complete: all 16 former LLM-unique kills are also caught by a NON-LLM isa fact, so **strict LLM-unique = 0** (16 against the pre-isa non-LLM pool).

## Novelty update (2026-11-01)
The FUZZ instruction now injects four fault kinds from silicon: data flip, start/stop-bit flip, dropped drive (lost ACK), and a one-tick glitch (edge-timing shift). A formal miter proves P=0 is exactly the original program, and the on-chip monitor flags injected start/stop faults with its own violation codes with zero false alarms.

## Submission pack draft (docs/JANE_STREET_SUBMISSION.md as of 2026-11-29, before the rewrite)

Kept verbatim; the numbers below are out of date (6x4 era). Current pack: [`JANE_STREET_SUBMISSION.md`](JANE_STREET_SUBMISSION.md).

#### Jane Street protocol-emulator ASIC competition: submission pack (DRAFT, not submitted)

Status: **not submitted, not pushed.** Jane Street has not yet published the final submission form.
Every external step below needs Harshitha's explicit OK.

### One-paragraph pitch
ProtoEmu is a 6x4-tile Tiny Tapeout chip on IHP 130 nm. It pairs a PIO-style programmable bit-bang engine with a
hardware USB 1.1 device:
* The engine's protocols are firmware. UART (8N1 and 8E1), SPI master modes 0–3, and I2C with repeated-start reads and
  clock stretching all run on the same silicon, loaded over SPI from the demo board's RP2040.
* The USB device runs at low or full speed and enumerates through endpoint 0.

The verification goes past simulation:
* The firmware itself is formally proven, unbounded, to emit correct UART, SPI and I2C waveforms while running on the real core RTL.
* The gate-level netlist matches the RTL pin-for-pin over 15,000 clocks.
* The AI-written USB block was reviewed line by line, which found 5 real issues. It was checked with independent models and
  published vectors, its device FSM has 11 unbounded invariants, and its bit layer loopback is formally complete for short
  full-speed packets. 23 of 24 seeded errors are caught; the survivor is argued equivalent.
* Line and toggle coverage are 100 %. The real demo-board script runs end to end in RTL and gate-level simulation.

### Research foundation: NumGate
- The AI-assisted verification angle builds on the author's preprint NumGate, *When the Checker Is Noisier Than the Model* (2026). The PDF is at `paper/NumGate_Harshitha_Venkatesh.pdf`, the code at https://github.com/harshitha-venkatesh-2204/NumGate, and the citation in `CITATION.cff`.
- The idea carried over is that an AI proposes, a mechanical checker decides, and the checker is itself measured with seeded errors.
- That idea shows up three ways in the chip:
  - USB mutants: 23/24 killed.
  - The on-chip monitor ("NumGate in silicon").
  - AI-proposed properties checked by SymbiYosys.
- Being honest about it:
  - NumGate studies LLM-written business notes, not hardware, so the link is methodological.
  - The preprint is not peer reviewed and has no arXiv id.
  - In Direction 3 the scripted proposer beats the local LLM: 31/137 mutants killed against 4/137.

### What a judge can verify in 10 minutes
| claim | where | command |
|---|---|---|
| 28 simulation tests pass (21 + 6 USB + demo) | `test/` | `cd test && python run_cocotb.py && TESTMOD=test_usb python run_cocotb.py && TESTMOD=test_demo python run_cocotb.py` |
| USB FSM invariants | `formal/usb_dev.sby` | `sby -f formal/usb_dev.sby prove` (~1 min) |
| USB loopback complete, ≤1 byte | `formal/usb.sby` | `sby -f formal/usb.sby bmc1 q` (~1 min) |
| coverage 100/100 | `docs/coverage/summary.md` | `SIM=verilator RTL_COV=yes python run_cocotb.py` (see VERIFICATION §3) |
| firmware proofs | `formal/fw_*.sby` | `sby -f formal/fw_uart.sby` |
| USB seeded errors | `docs/usb_mutants.md` | `python3 tools/mutate_usb.py` (several minutes) |
| gate-level equals RTL | `test/rtl_pin_trace.json` | `GATES=yes ... python run_cocotb.py` |
| area | `synth/stat.txt` | `tools/synth.sh` |

### AI usage statement (for the form)
An LLM agent wrote most of the RTL, tests and proofs under Harshitha's direction. It produced the whole USB block
in one session (2026-10-30). Acceptance was gated on checks the generated code could not satisfy by construction:
* independent Python models
* published USB known-answer vectors
* mutation testing
* formal proofs

`docs/AI_USB.md` lists the bugs caught this way. One of them was in the AI's own checker.

### CAN, for a judge (added 2026-11-27)
The core runs a CAN 2.0A transmitter with arbitration-loss detection and a listen-only receiver, a protocol it was never designed for, with no silicon change. See the waveform [`img/can_arbitration_loss.png`](img/can_arbitration_loss.png) (from the RTL simulation), the unbounded transmitter proof K1-K4 (`formal/fw_can_tx.sby`) and receiver proof R1-R4 (`formal/fw_can_rx.sby`), and `test_can_rx_clock_mismatch` (far node 0.4 % fast / 1.7 % slow / rising edges up to 25 % of a bit late; the 75 % sample point is checked in simulation and a one-tick-shifted sample point is caught: 3/3 mutants killed). On the transmit side, `test_can_tx_clock_mismatch` (ACKer 0.4 % fast or releasing the ACK late; arbitration winner 0.4 % fast or 1.2 % slow) killed all 19 sample-point survivors of the transmitter (157/186). On 2026-11-30 `test_can_tx_end_of_frame` (an error flag at end-of-frame bit 6 or 7; a 5-bit recessive run right after an early arbitration loss) killed 5 more: **162/186** ([`fw_mutants_can_tx_rerun_1130.md`](fw_mutants_can_tx_rerun_1130.md)). On 2026-12-01 a one-instruction firmware fix (59 words before and after) made the transmitter read through end-of-frame bit 7, so a late error flag reaches the host; RTL 21/21 and GL 21/21, the transmitter proof and its cover pass again. A full mutation run on the fixed firmware scores **158/186** ([`fw_mutants_can_tx_1201.md`](fw_mutants_can_tx_1201.md)): the 4 kills lost are padding and end-count mutants that the 8-bit end of frame makes equivalent unless an overload flag follows (argued, not proved). On 2026-12-03 an exhaustive end-of-frame simulation of the RTL (10 frames x all 4096 patterns of the 12 bits after the CRC delimiter; [`can_tx_eof_equiv_1203.md`](can_tx_eof_equiv_1203.md)) showed the 3 padding mutants equivalent on a legal bus (0/40 legal runs differ; they differ only with an overload or error flag) and the 4th (`set y 7` -> 8) not equivalent (an extra byte after some lost arbitrations: a test gap). The score stays 158/186. Limits: no ACK or error frames (needs on-chip CRC-15), stuffing and CRC-15 done by the host, hard sync on SOF only, no hardware test, local runs rather than CI sign-off. Details: `docs/PROTOCOLS.md`. Worked example from idea to proofs, mutation testing and the clock test, on one page: [`WALKTHROUGH_CAN.md`](WALKTHROUGH_CAN.md). On 2026-12-04 a test-only change (a lost arbitration whose frame end falls on a byte boundary, plus an exact byte-count check after every lost arbitration) caught `set y 7` -> 8, the one end-of-frame mutant the 2026-12-03 simulation showed was not equivalent: **159/186**, confirmed by a full re-run of all 186 (`fw_mutants_can_tx_1204.md`). On 2026-12-05 the same simulation, extended to 8 cores, checked the 6 older end-count survivors (`set y 6` -> 5/7 at lines 36, 55, 63) on 73,728 runs ([`can_tx_endcount_equiv_1205.md`](can_tx_endcount_equiv_1205.md)): all 6 give the same host bytes on every legal bus pattern (the 4 lost-arbitration ones on every pattern, error flags included), so the 2026-11-30 argument holds; shown by simulation, not proved. Score unchanged at 159/186.

### Honest weaknesses
See `docs/COMPETITIVE_REVIEW.md`. The biggest is that nothing has run on hardware. Status: **NO-GO for publish** until Harshitha says otherwise.

### Checklist before submitting (each needs her OK)
1. Choose the GitHub account, rename `top_module` to `tt_um_<github-user>_protoemu`, and fill `author`/`discord` in `info.yaml`.
2. Review the USB RTL by hand; we recommend a read of `usb_dev.v` at minimum.
3. **Public push** to a GitHub repo made from the TT IHP template. This triggers the free GDS Action. Then check
   `docs/GITHUB_ACTION.md`: GDS, precheck, DRC/LVS, 48 MHz STA and gl_test must all be green.
4. Optional: the Jane Street interest sign-up form. Non-binding, but it is a sign-up.
5. Final Jane Street submission form when it is published (before 18 Jan 2027).
6. No payment is needed. Jane Street funds the winners' tapeout. A self-funded TT shuttle would be about €1,680 for 24 tiles and is **not** planned.

### Update 2026-10-31: novelty features
These features are built and verified in simulation and formal; there is no hardware run. See README "Novelty".
- Monitor and checker mode.
- FUZZ.
- Proof-carrying firmware. Its proposer is scripted; state this honestly on the form, and do not call it AI-proposed.

Still DRAFT. Nothing is submitted or pushed. The form submission and any public push need Harshitha's OK.

### Update 2026-11-01: numbers to quote
- Coverage 100 % line / 100 % toggle (304/304, 2404/2404).
- RTL tests 23 + 8 + 1 + 13 PASS; gate level 22 (+1 skip) + 8 + 13 PASS.
- All formal proofs PASS, including a 337 s unbounded proof that FUZZ P=0 equals the original program.
- 10,895 cells, ~163.6 k µm², ~29 % of 6x4.
- Honest weaknesses to add: data-bit faults need sniff compare (one provable protocol alias found); no proof of fault behaviour at P≠0; (the earlier intermittent monitor-test failure was a test-bench bug, fixed, 63/63 seeds pass); Direction 3: the scripted proposer remains the stronger one. A local open LLM proposer now exists (40/131 accepted, 4/137 mutants killed vs scripted 31/137). Present it as "AI proposes, formal checks", with these numbers, and do not overclaim.
- Status: NOT submitted. Every checklist item still needs her OK.

### Local LLM property proposer, v2 update (Nov 2026)
The scripted proposer is still stronger: 125/129 proved, 31/137 mutants killed. The local 7B LLM v2 (grammar, few-shot, 3 samples) proved 130 properties and killed 16/137, up from 4/137 in v1. Scripted ∪ LLM kills 32/137, with one new kill (i2c_master pc11_jmp+1). Counterexample repair and a proposer targeted at surviving mutants were measured and gave **no** extra kills. Formal verification rejected every false proposal. Full numbers are in docs/pcasm_llm_results.md. This is a supporting experiment, not a headline claim. Publish: NO-GO.
