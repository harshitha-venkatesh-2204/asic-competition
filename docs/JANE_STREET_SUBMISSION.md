# Jane Street protocol-emulator ASIC competition: submission pack (DRAFT, not submitted)

Status: **not submitted, not pushed.** Jane Street has not yet published the final submission form.
Every external step below needs Harshitha's explicit OK.

## One-paragraph pitch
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

## Research foundation: NumGate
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

## What a judge can verify in 10 minutes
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

## AI usage statement (for the form)
An LLM agent wrote most of the RTL, tests and proofs under Harshitha's direction. It produced the whole USB block
in one session (2026-10-30). Acceptance was gated on checks the generated code could not satisfy by construction:
* independent Python models
* published USB known-answer vectors
* mutation testing
* formal proofs

`docs/AI_USB.md` lists the bugs caught this way. One of them was in the AI's own checker.

## CAN, for a judge (added 2026-11-27)
The core runs a CAN 2.0A transmitter with arbitration-loss detection and a listen-only receiver, a protocol it was never designed for, with no silicon change. See the waveform [`img/can_arbitration_loss.png`](img/can_arbitration_loss.png) (from the RTL simulation), the unbounded transmitter proof K1-K4 (`formal/fw_can_tx.sby`) and receiver proof R1-R4 (`formal/fw_can_rx.sby`), and `test_can_rx_clock_mismatch` (far node 0.4 % fast / 1.7 % slow / rising edges up to 25 % of a bit late; the 75 % sample point is checked in simulation and a one-tick-shifted sample point is caught: 3/3 mutants killed). On the transmit side, `test_can_tx_clock_mismatch` (ACKer 0.4 % fast or releasing the ACK late; arbitration winner 0.4 % fast or 1.2 % slow) killed all 19 sample-point survivors of the transmitter, which is now 157/186. Limits: no ACK or error frames (needs on-chip CRC-15), stuffing and CRC-15 done by the host, hard sync on SOF only, no hardware test, local runs rather than CI sign-off. Details: `docs/PROTOCOLS.md`. Worked example from idea to proofs, mutation testing and the clock test, on one page: [`WALKTHROUGH_CAN.md`](WALKTHROUGH_CAN.md).

## Honest weaknesses
See `docs/COMPETITIVE_REVIEW.md`. The biggest is that nothing has run on hardware. Status: **NO-GO for publish** until Harshitha says otherwise.

## Checklist before submitting (each needs her OK)
1. Choose the GitHub account, rename `top_module` to `tt_um_<github-user>_protoemu`, and fill `author`/`discord` in `info.yaml`.
2. Review the USB RTL by hand; we recommend a read of `usb_dev.v` at minimum.
3. **Public push** to a GitHub repo made from the TT IHP template. This triggers the free GDS Action. Then check
   `docs/GITHUB_ACTION.md`: GDS, precheck, DRC/LVS, 48 MHz STA and gl_test must all be green.
4. Optional: the Jane Street interest sign-up form. Non-binding, but it is a sign-up.
5. Final Jane Street submission form when it is published (before 18 Jan 2027).
6. No payment is needed. Jane Street funds the winners' tapeout. A self-funded TT shuttle would be about €1,680 for 24 tiles and is **not** planned.

## Update 2026-10-31: novelty features
These features are built and verified in simulation and formal; there is no hardware run. See README "Novelty".
- Monitor and checker mode.
- FUZZ.
- Proof-carrying firmware. Its proposer is scripted; state this honestly on the form, and do not call it AI-proposed.

Still DRAFT. Nothing is submitted or pushed. The form submission and any public push need Harshitha's OK.

## Update 2026-11-01: numbers to quote
- Coverage 100 % line / 100 % toggle (304/304, 2404/2404).
- RTL tests 23 + 8 + 1 + 13 PASS; gate level 22 (+1 skip) + 8 + 13 PASS.
- All formal proofs PASS, including a 337 s unbounded proof that FUZZ P=0 equals the original program.
- 10,895 cells, ~163.6 k µm², ~29 % of 6x4.
- Honest weaknesses to add: data-bit faults need sniff compare (one provable protocol alias found); no proof of fault behaviour at P≠0; (the earlier intermittent monitor-test failure was a test-bench bug, fixed, 63/63 seeds pass); Direction 3: the scripted proposer remains the stronger one. A local open LLM proposer now exists (40/131 accepted, 4/137 mutants killed vs scripted 31/137). Present it as "AI proposes, formal checks", with these numbers, and do not overclaim.
- Status: NOT submitted. Every checklist item still needs her OK.

### Local LLM property proposer, v2 update (Nov 2026)
The scripted proposer is still stronger: 125/129 proved, 31/137 mutants killed. The local 7B LLM v2 (grammar, few-shot, 3 samples) proved 130 properties and killed 16/137, up from 4/137 in v1. Scripted ∪ LLM kills 32/137, with one new kill (i2c_master pc11_jmp+1). Counterexample repair and a proposer targeted at surviving mutants were measured and gave **no** extra kills. Formal verification rejected every false proposal. Full numbers are in docs/pcasm_llm_results.md. This is a supporting experiment, not a headline claim. Publish: NO-GO.
