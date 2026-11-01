# Directions 1–3 as built (2026-10-31)

Related work and citations: `docs/NOVELTY_LITERATURE.md` §1A (runtime verification), §1B (formal/LLM), §1C (fuzzing).
Its citations were checked against Crossref/arXiv in commit e144c66. No new citations were added here.

## Direction 1: monitor / checker mode ("verifier on a chip")
This is "NumGate in silicon": a rule-based gate checks live traffic against the spec, after NumGate (H. Venkatesh, *When the Checker Is Noisier Than the Model*, preprint 2026; [PDF](../paper/NumGate_Harshitha_Venkatesh.pdf), [code](https://github.com/harshitha-venkatesh-2204/NumGate)). In Direction 3, the AI proposes and formal checks the proposal, which is the same pattern.
**Hardware** (`src/pe_core.v`, `src/project.v`)
- Host ctrl bit 3 (`mon`): in monitor mode `uio_oe` is forced to 0, so the chip only listens.
- Opcode 6 (`CHK`):
  - `expect PIN LVL CODE`: a violation if the pin is not at LVL.
  - `tst PIN`: sets `lb`, no violation.
  - `within PIN LVL CODE`: stalls up to Y ticks, decrementing Y, and raises a violation on timeout.
  - `viol CODE`: an unconditional violation.
- Violation latch: valid, 6-bit code, PC and 16-bit timestamp are kept for the *first* violation. A saturating 8-bit count records all of them. Cleared by ctrl bit 2.
- Host readout: commands 0x0A–0x0C.

**Firmware**
| file | checks | codes |
|---|---|---|
| `firmware/chk_uart.pe` (22 words) | false start, framing, baud window; sniffed bytes go to the RX FIFO | 1, 2, 3 |
| `firmware/chk_i2c.pe` (36 words) | SDA falls while SCL is low on an idle bus; SDA changes while SCL is high mid-byte; NACK; sniffed bytes | 1, 2, 5 |
| `firmware/chk_spi_mode{0..3}.pe` (39–41 words, from `tools/gen_chk_spi.py`) | CPOL at CS, bit count is a multiple of 8, MOSI hold | 1, 2, 3 |

**Tests** (`test/test_monitor.py`, 10 tests)
- Every test runs a watchdog that asserts `uio_oe == 0` on every clock.
- Valid traffic produces no violations:
  - UART: 32 bytes.
  - I2C: writes and a repeated START.
  - SPI: all 4 modes with 1-, 2- and 4-byte frames.
- Corrupted traffic is flagged with the expected code:
  - UART: framing, glitch, late stop-bit fall.
  - I2C: dropped ACK, SDA glitch while SCL is high (rising and falling), idle fall.
  - SPI: bad CPOL, 7 and 9 bits, hold violation on a 1 bit and on a 0 bit.
  - A protocol-legal data bit flip is caught by comparing the sniffed bytes.
- Measured UART baud tolerance is −1.6 %..+1.6 % with no violations. ±12.5 % is flagged. The test pins the band to at most ±3.1 %.
- WITHIN test: a pin that comes back in time causes no violation; a stuck pin gives code 3.

**Formal**
- M1 (`project.v`): `mon → uio_oe == 0`. Proven unbounded by k-induction in `wdt.sby`.
- C1–C4 (`pe_core.v`, `core.sby`, k-induction, PASS). Failing checks are re-decoded independently from the instruction bits.
  - C1 soundness: the latch or count only moves after an executed failing check.
  - C2 completeness: every executed failing check is latched and counted (saturating).
  - C3 first violation wins: code, PC and timestamp are frozen once latched and match the check when it is latched. Clear works.
  - C4 WITHIN: each stalled tick decrements Y, so the wait is bounded.
- Assertion sanity, by mutating the RTL against `core.sby`:
  - 4 of 6 RTL mutants fail the proof.
  - 1 is UNKNOWN: the count saturating at 0xFE cannot be reached in 8-step induction.
  - 1 is equivalent: dropping `fz_p != 0` changes nothing because `lfsr < 0` is never true.
- **No-false-alarm is not proven formally against an abstract protocol model.** Evidence for it comes from simulation (the valid traffic above) and from pcprove's `cert_state_space`, `pc_range` and `pinN_never_driven` proofs on the checker programs. A per-protocol "iff" proof against a reference model is still open.

**Mutants** (`docs/checker_mutants.md`): **21/23 killed**. F03 (late window) is likely near-equivalent at tick = bit/8. F08 (I2C mid-byte START accepted) has no distinguishing test yet.

## Direction 2: FUZZ
- `fuzz P` (opcode 6, sub-op 3, arg[6]=1): each OUT bit is inverted when `lfsr[3:0] < P`, so P is in 16ths.
- The 16-bit Galois LFSR is seeded from the host (soft reset reloads the seed; 0 is replaced by 1). It only advances on OUT while P≠0.
- The 16-bit `fz_cnt` is read with command 0x0D.
- Formal (`core.sby`, PASS):
  - F1: P=0 ⇒ the emitted bit equals the program's bit, for every state.
  - F2: `fz_cnt` goes up by exactly one per inverted OUT bit and is otherwise stable.
- Tests:
  - With P=0 the output is bit-identical to the plain program.
  - The same seed gives the same output; `fz_cnt` equals the number of flips counted on the wire.
  - Rate over 512 bits:

    | P | flips | expected (±1σ) |
    |---|---|---|
    | 1 | 30 | 32 ± 5.5 |
    | 4 | 125 | 128 ± 9.8 |
    | 8 | 259 | 256 ± 11.3 |

    All three are within 1σ.
  - Closed loop: the UART TX is fuzzed and `chk_uart` sniffs it. 71 injected bit faults in 27 frames; all 27 corrupted frames were caught, with 0 false alarms.
- Fault kinds (2026-11-01): `fuzz P [flip|flipx|drop|glitch]`, kind in arg[5:4].
  - flip: OUT bits only. flipx: OUT and SET (corrupts UART start/stop). drop: the pin is released (lost ACK on open drain). glitch: inverted value for one tick, then restored (also a one-tick edge shift).
- P=0 equivalence: `formal/fuzz_p0.sby` proves (unbounded, ABC PDR, 337 s) that a core with FUZZ P=0 is output-identical to a core with the fuzzer compiled out, for any 64-word program. Removing the P=0 assumption makes it FAIL (vacuity check).
- Closed loop on monitor codes (24 frames each, zero false alarms):

  | run | wire-changed frames | caught by violation code | caught by code or sniff |
  |---|---|---|---|
  | flipx start/stop | 21 | 18 (codes 2/3) | 21 |
  | glitch | 24 | 0 (tolerated by design) | 0 |
  | drop | 21 | 0 | 21 (sniff) |
  | flipx all bits | 24 | 16 | 24 |
- Fuzzer mutants Z01–Z08: 8/8 killed (`docs/fuzzer_mutants.md`).
- I2C dropped-ACK closed loop: fuzzed target, 63 seeds, 567/567 dropped ACKs flagged with code 5, 0 false alarms.
- Protocol alias: start flipped high + bit 0 flipped low on 0xFF is a valid frame; a reference decoder proves such frames undetectable (7 of 63 seeds had one). Every other changed frame is caught.
- Limits: data-bit flips need sniff compare (legal frames by construction); glitches tolerated by design; no proof of kind behaviour at P≠0; a ±k % bit-period shift is not implemented (only approximated by the one-tick glitch).

## Direction 3: proof-carrying firmware (`tools/pcprove.py`)
See `docs/pcprove_results.md`.
- The proposer is **scripted and rule-based. No LLM or API was used.**
- Acceptance was **125/129 (97 %)** across 7 programs. This is high because the proposer is conservative.
- Accepted properties killed **31/137 (23 %)** of program mutants. They are shape and safety invariants, not functional specs.
- The P4-style spec generator was not built.

### AI-driven property proposal (local LLM)
Local-LLM proposer (Qwen2.5-Coder-7B Q4_K_M through llama.cpp on CPU, bound to 127.0.0.1 only, no API, key or cloud): `tools/pcasm_llm_propose.py`, same harness and mutants as pcprove. On the same 7 programs it made 131 proposals. 94 passed the syntax check, 40 were PROVED, 24 were refuted with a counterexample, 14 were BOUNDED, 14 were rejected as tautologies and 2 as vacuous, with 0 timeouts. Accepted properties killed **4/137 (3 %)** of mutants, against 31/137 (23 %) for the scripted proposer, and none that the script missed. The 3B model did worse: 9 accepted, 1/137 killed. Formal rejected every false proposal. The LLM is weaker than the script but adds timing/relational properties. Details and reproduction are in `docs/pcasm_llm_results.md`.

### Local LLM property proposer, v2 update (Nov 2026)
The scripted proposer is still stronger: 125/129 proved, 31/137 mutants killed. The local 7B LLM v2 (grammar, few-shot, 3 samples) proved 130 properties and killed 16/137, up from 4/137 in v1. Scripted ∪ LLM kills 32/137, with one new kill (i2c_master pc11_jmp+1). Counterexample repair and a proposer targeted at surviving mutants were measured and gave **no** extra kills. Formal verification rejected every false proposal. Full numbers are in docs/pcasm_llm_results.md. This is a supporting experiment, not a headline claim. Publish: NO-GO.
