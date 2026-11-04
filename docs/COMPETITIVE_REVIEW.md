# Competitive review: how a skeptical MIT/Stanford hardware PhD student would attack ProtoEmu

Written 2026-10-30 as an adversarial self-review. It plays the strongest competing team reading the repo with intent to
find reasons it should *not* win. Weaknesses are ranked by how much they would hurt with judges, and each has a concrete plan.
Status: **NO-GO for publish** until Harshitha decides otherwise.

The research foundation for the AI-verification angle is NumGate (H. Venkatesh, *When the Checker Is Noisier Than the Model*, preprint 2026; [PDF](../paper/NumGate_Harshitha_Venkatesh.pdf), [code](https://github.com/harshitha-venkatesh-2204/NumGate)). The link is methodological, since that paper is about LLM-written business notes. It is a preprint with no arXiv id and no peer review.

## What they would concede
* Firmware-level formal proofs are unusual for a TT entry: UART, SPI 0–3 and I2C are proven unbounded on the real core RTL.
* The verification record is real:
  * 100 % line/toggle coverage
  * gate-level = RTL pin trace over 15,000 clocks
  * 23/24 USB mutants killed
  * unbounded USB FSM invariants
  * the real demo script runs against both RTL and netlist
* AI use is disclosed and audited, including bugs in the AI's own checker.
* (2026-10-30, iteration 3) Line impairments (D+/D- skew plus ±2 % clock drift) are tested, and the watchdog is proven; each found a real bug that is now fixed.

## Ranked weaknesses

| rank | critique (their words) | why it matters | plan | effort |
|---|---|---|---|---|
| 1 | "Zero hardware evidence. Nothing ran on an FPGA, let alone enumerated on a real PC." | Judges weight working demos above simulation. A USB device that has never met a real host is a claim, not a result | Port to an iCE40/ECP5 board (the TT demo-board RP2040 + a cheap iCE40 breakout, or an existing lab FPGA). Get LS enumeration on Linux (`lsusb`, `dmesg`) and a UART/SPI/I2C loop against real parts. Record video + logic-analyser traces. **Needs her OK if any purchase is involved** | 1–2 weeks |
| 2 | "USB through Tiny Tapeout IHP pads is not USB-compliant. Full speed is fiction on this I/O." | It undercuts the headline feature | Make LS the stated target. Specify external components (22 Ω series, 1.5 kΩ switched pull-up, optional USB PHY such as a USB1T11A). Measure on the FPGA with the same pin constraints. Say this up front in README/info.md | 2 days docs + FPGA check |
| 3 | "No signoff STA, no GDS, no DRC/LVS. Your 2.61 ns is a yosys/ABC guess." | Unverified physical design is a submission risk | First GitHub Action run, once she approves a push. Treat `GITHUB_ACTION.md` as the pass/fail checklist. Fix density/antenna issues before calling it done | 1 day after push |
| 4 | "Your USB formal proof is complete only for ≤2-byte full-speed packets; LS and 3–8 bytes are bounded." | Shows the limits of the formal claim | Add a phase/ones-count inductive invariant set for `usb_rx` and `usb_tx` separately (assume-guarantee) so PDR/k-induction converges independent of payload length. Then prove LS with a P-parametric harness | 3–5 days |
| 5 | "The ISA is a PIO clone. Where is the novelty?" | Originality is a judging axis | Make the differentiator explicit: proven firmware + USB in 6x4. Add one feature the PIO lacks and that the demo uses, e.g. a USB-to-engine FIFO bridge (USB-serial in hardware), to show integration | 1 week |
| 6 | "Only EP0. A real device needs an interrupt/bulk endpoint to do anything useful." | The USB block is a demo of enumeration only | Add EP1 bulk IN/OUT bridged to the engine FIFOs, with tests, mutants and D-style invariants. Re-check area (~+3 k µm² est.) | 1 week |
| 7 | "100 % coverage with exclusions." | Exclusions can hide holes | Exclusions are listed (constant-by-construction bits only, VERIFICATION §3). Add a formal assert that those bits really are constant, so the exclusion is proven rather than asserted | **Closed 2026-10-30:** usb_dev D12/D13 prove `last[1:0]` and `size[3:2]` constant (unbounded PDR) |
| 8 | "The watchdog and I2C multi-master are simulation-only. I2C bus-busy detection uses level only." | Robustness claims lack proofs; a bus that is idle-high but mid-transfer elsewhere can be misjudged | Add a watchdog formal property (fires iff stalled ≥ (w+1)·256 clocks on one PC; never during progress). Add a START/STOP-tracking busy flag in firmware, with an arbitration test against a second master starting mid-byte | **Watchdog half closed 2026-10-30:** W1–W4 proven unbounded (k-induction); the proof found a real missed-fire bug when the limit is lowered mid-stall, now fixed and regression-tested. I2C START/STOP busy tracking still open |
| 9 | "The demo is simulated, MicroPython running through a Pin shim." | Same as #1, smaller | It goes away with #1. Keep the shim as a regression test | — |
| 10 | "One surviving mutant, and the mutant set is hand-written by the same AI." | Possible bias in the error model | M09 has a written equivalence argument. Add an automated mutation tool (e.g. yosys-based operator mutation over all USB expressions) and report the kill rate | **Mostly closed 2026-11-01:** `tools/mutate_usb_auto.py` (509 operator mutants, not hand-picked): 488/509 killed (95.9 %). The 3 new kills came from a spec-based test (`test_usb_resync_margins`) that exposed an untested path: clean-edge resync under clock error. 4 survivors PROVEN equivalent (unbounded Yosys equiv_induct), 2 made unreachable by the new usb_dev D15 proof, 12 argued only, 3 ±1-clock timing changes inside spec. Still open: formal proofs for the 12 argued ones (the PDR miter did not converge in 15 min) |
| 11 | "Single 48 MHz clock, no clock-domain or reset-synchroniser analysis for the async USB lines." | Metastability at the D+/D- inputs | Check that the 2-flop synchronisers on the USB inputs exist; document the MTBF estimate; review with a CDC lint pass | **Partly done 2026-10-30:** separate 2-flop synchronisers on D+/D- confirmed; their 1-clock skew was modelled in a new test, which found and fixed a receiver resync bug (VERIFICATION §6). MTBF figure and a CDC lint pass still open |
| 12 | "No power estimate." | Minor for TT, but a PhD reviewer will ask | Rough power from switching activity (VCD from the demo run) after the GDS run | 0.5 day |

## Bottom line from the critic
Strong verification story for a TT-sized design, and well ahead of most entries on rigour. Until #1–#3 are closed it is still
a well-tested simulation, and a hardware-first competitor with a working FPGA demo would beat it on the stage.

## Update 2026-10-31: head-to-head benchmark
See `docs/COMPETITIVE_BENCHMARK.md`. Summary:
* We lead on verification and the AI story.
* We trail Tempo (routed 6x4 GDS) and WilliamZhang20 (SRAM imem, action lanes, GDS preflight) on physical evidence and novelty.
* Weaknesses #1 (no hardware) and #2 (no GDS) are confirmed as the top gaps. Novelty is added as the swing gap ("most novel" designs get taped out).
* New top actions: inline protocol-checker mode; GDS via the Action (needs push OK); FPGA USB demo (needs purchase OK); SRAM imem; paper-style write-up.


## Update 2026-11-01 (Direction 2)
- Intermittent monitor-test failure root-caused (test-bench window bug + a provable UART protocol alias) and fixed; 63/63 random seeds pass.
- New I2C dropped-ACK closed loop: 567/567 dropped ACKs flagged, 0 false alarms.
- Remaining honest gaps: no silicon, no GDS, no P≠0 fault-kind proof, data-bit faults need sniff compare, Direction 3 proposer not yet LLM-backed.

## Update 2026-11-01 night (weakness #10)
- Automated USB mutation re-run on current RTL: 485/509, then 488/509 (95.9 %) after one new spec-based test.
- The new test found a real test gap, not an RTL bug: clock error had only been tested together with D+/D- skew, so a sampler that never re-times on clean J/K edges (mutants A007/A009) passed every test.
- New unbounded equivalence tool (`tools/equiv_usb_induct.py`) and proof D15. Triage: `docs/usb_mutants_auto_triage.md`.
- Unchanged top gaps: #1 no hardware, #2 FS on TT pads, #3 no GDS/STA, #4 USB loopback complete only to 2 bytes.

## Update 2026-11-02 (weakness #3: no GDS/STA)
- Closed: first real GDS through the Tiny Tapeout flow. gds, precheck (0 errors) and post-PnR gate-level tests all PASS. Signoff STA at 48 MHz: setup WNS +6.62 ns, hold WNS +0.11 ns, 0 violations, 24.4 % utilization, DRC 0, LVS clean (`docs/GDS_SIGNOFF.md`). The master `gds` check was red only because `src/config.json` was missing.
- New open items a critic would pick at: 1 max-cap violation, thin hold margin (0.11 ns), viewer job off because Pages stays disabled.
- Combined certificate (scripted + trace + LLM facts re-proved together, all 137 mutants at depth 12): see `docs/COMBINED_CERT.md`.
- Unchanged top gaps: #1 no hardware, #2 FS on TT pads, #4 USB loopback complete only to 2 bytes; LLM proposer adds ~0 kills.
- Publish: still **NO-GO**.

## Update 2026-11-03
- Combined certificate finished (all 137 mutants, uniform depth 12): **32/137 combined vs 31/137 scripted-only**. The single extra kill is trace-mined (chk_i2c pc2_code); LLM facts add 0 unique kills. This is now stated plainly in README so a critic cannot say the LLM result is inflated.
- GDS config hardening attempted on a separate PR (max-fanout constraint for the max-cap violation, larger hold margin); see that PR and `docs/GDS_SIGNOFF.md` for whether CI confirmed it.
- Unchanged top gaps: #1 no hardware, #2 FS on TT pads, #4 USB loopback complete only to 2 bytes; pc-conditioned single-state invariants are saturated, so temporal/cycle-budget properties are the next verification step.
- Publish: still **NO-GO**.

GDS hardening result (2026-11-03): the hold/max-cap config branch passed gds, precheck and post-PnR GL in CI run 41570586430: 0 max-cap violations (was 1), hold WNS +0.266 ns (was +0.109), setup +6.61 ns, 13,233 cells, 27.3 % utilization. The physical-signoff gap is closed for the CI flow; remaining gaps are unchanged (no hardware, USB FS on TT pads unproven in silicon, USB loopback proof only to 2 bytes, LLM proposer adds 0 unique kills). Publish: still NO-GO.
