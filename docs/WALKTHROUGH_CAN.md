# Walk-through: putting CAN on a chip that was never designed for it

## In one minute

* **The idea:** the chip has no CAN hardware and no CRC logic, yet a 56-word program turns it into a CAN 2.0A transmitter that can lose arbitration cleanly, and a 16-word program into a listen-only receiver. The host does the bit stuffing and the CRC.
* **The evidence:** a two-node bus model written from ISO 11898-1 acknowledges only good frames; all six CAN tests pass on RTL and at gate level; unbounded proofs K1-K4 (transmitter) and R1-R4 (receiver) run the real firmware on the real core; mutation testing: the tests catch 156 of 177 transmitter changes on the 56-word firmware (6 more shown harmless on a legal bus by simulation, 1 more rejected by the proof, 14 shown harmless by simulation (11 start-up/open-drain, 3 tail), none proved) and 45 of 52 receiver changes.
* **The lesson:** "harmless" is a claim to check, not a verdict. Mutants first judged harmless turned out to matter once the other node's clock was a little off (a wrong-clock test now catches all of them, section 6), and one more was caught only when every end-of-frame pattern was simulated (section 5). Each now has a test that catches it.
* **The limit:** no acknowledging other nodes' frames and no error frames, because those need a CRC computed on the chip (section 7).

Sections: [1 what the chip can do](#1-what-the-chip-can-and-cant-do) · [2 firmware](#2-the-firmware) · [3 bus model and tests](#3-the-other-end-of-the-bus) · [4 proofs](#4-proofs) · [5 mutation testing](#5-mutation-testing) · [6 wrong clock](#6-the-75-sample-point-against-a-wrong-clock) · [7 limits](#7-what-it-cant-do) · [reproduce](#reproduce)

This page follows one protocol from start to finish. CAN is the hardest one on the core, and it shows each step of the method: decide what the chip can do, write the firmware, test it against a model of the other end, prove the properties that matter, and break the firmware on purpose to see whether the checks notice.

The firmware, test bench and proofs on this page were written by Grok Bot, the AI assistant I worked with. The README says who did what.

CAN (Controller Area Network) is the bus in cars. Every node can talk, and when two start at the same moment the one with the lower ID wins, with no collision and no lost frame. The chip never had CAN in mind. The core has eight opcodes and four-deep FIFOs, and nothing in it computes a CRC.

## 1. What the chip can and can't do

A CAN node has to hold an exact bit time, read back what it's sending to detect arbitration loss, insert stuff bits, compute a 15-bit CRC and drive an acknowledge. The instruction set has no XOR, so the CRC can't be computed on the chip. The job splits instead. The host builds the whole frame, stuffing and CRC included, and the chip sends it on a fixed bit grid and watches the bus the entire time. That gives a transmitter that can lose arbitration cleanly, and a receiver that listens without ever driving a pin.

The clock divider is 23 at 48 MHz, so a tick is 0.5 µs and a bit is 16 ticks, 8 µs, which is 125 kbit/s. The chip changes its output at tick 0 and reads the bus at tick 12, three quarters of the way through the bit.

## 2. The firmware

The transmitter is 56 words ([`firmware/can_tx.pe`](../firmware/can_tx.pe)) and the listen-only receiver is 16 ([`firmware/can_rx.pe`](../firmware/can_rx.pe)). Arbitration needed no new instruction. After sending each bit, the transmitter checks what it sent, then reads the bus:

```
chk:    tst TXD               # what did we just send?
        jmp lb s1
        in RXD msb            # sent 0: read the bus
        jmp txi [2]
s1:     in RXD msb            # sent 1: read the bus
        jmp lb ok             # read 1 too: fine
lostA:  set y 6               # sent 1, read 0: another node is dominant
        flag 1                # report it, stop driving, keep receiving
```

If the chip sends a 1 and reads a 0, someone with a lower ID is talking. The chip lets go of the line, sets a flag, and carries on reading, so what comes back is the winner's frame. Both branches take the same number of ticks, so the bit grid never shifts.

## 3. The other end of the bus

The test bench has a two-node bus written from ISO 11898-1. The bus is wired-AND, so a dominant 0 from either node wins. The second node syncs on the start of frame, samples at 75%, removes stuff bits, parses the frame and checks the CRC-15. The test checks the CRC code against the catalogue value (CRC-15/CAN of "123456789" is 0x059E). The node acknowledges a frame only if its CRC is good. It can also transmit, either together with the chip to force an arbitration, or by itself.

The tests, in [`test/test_protocols.py`](../test/test_protocols.py):

* `test_can_tx_ack_and_crc` sends five frames. The four with good CRCs are acknowledged. The fifth has a wrong CRC on purpose and isn't.
* `test_can_tx_arbitration` runs three cases. The chip loses to a node with a lower ID and reads back the winner's frame intact. The chip beats a node with a higher ID, and that node acknowledges the chip's frame. And the chip loses on the last bit of a stream byte, where the firmware has its own copy of the check.
* `test_can_rx_listen_only` sends four back-to-back frames and checks that the chip drives nothing and the host recovers every frame.
* `test_can_rx_clock_mismatch` and `test_can_tx_clock_mismatch` are described in section 6.
* `test_can_tx_end_of_frame` makes the end of the frame matter. Another node flags an error at end-of-frame bit 6, and the chip's readback must show it, so the host knows to retransmit. The same flag at bit 7 must show too: the standard makes a frame valid for its transmitter only after bit 7. Until 2026-12-01 the chip stopped reading at bit 6 and missed it; a one-instruction firmware fix (below) closed that. And the chip loses arbitration early to an ID with five recessive bits in a row, which it must not mistake for the end of a frame. Since 2026-12-04 it also loses arbitration to a frame whose end falls on a byte boundary, and every lost arbitration checks the exact number of bytes read back.

All six pass on the RTL with the fixed firmware and the current tests (whole suite 21/21, [RTL log](../logs/test_protocols_rtl_1204.log), 2026-12-04). They also pass on the gate-level netlist (suite 21/21, [gate-level log](../logs/test_protocols_gl_1204.log), 2026-12-04). The first run on the fixed firmware is in the [2026-12-01 RTL](../logs/test_protocols_rtl_1201.log) and [gate-level](../logs/test_protocols_gl_1201.log) logs.

**The end-of-frame fix (2026-12-01).** The receive loop counts recessive bits in a row and stops at the end of frame. Every dominant bit used to reset the count to 7; now it resets it to 8. After an acknowledged frame that covers the acknowledge delimiter and all 7 end-of-frame bits, so a dominant bit 7 lands in the readback, and the host reads one more byte (it already reads until the chip halts). One immediate changed (`set y 6` to `set y 7`); the program is still 59 of 64 words.

![The chip losing arbitration](img/can_arbitration_loss.png)

That picture is drawn from the simulation's waveform file, with no hand-drawn edges. The chip sends ID 0x123 and the other node sends 0x122. They match until the last ID bit, where the chip sends a 1 and reads a 0. TXD goes quiet for the rest of the frame and the bus carries on with the winner.

## 4. Proofs

Both proofs pass ([TX log](../logs/fw_can_tx_prove_1201.log), re-run on the fixed firmware 2026-12-01, [RX log](../logs/fw_can_rx_prove_1126.log)). Simulation shows the cases someone thought to write. The proofs cover every input. Both run the real firmware on the real `pe_core.v` with a free RXD, so any bus, any other node and any glitch. The assumptions are that the host keeps the FIFOs serviced and that TXD reads back what the chip drives.

For the transmitter ([`formal/fw_can_tx.sby`](../formal/fw_can_tx.sby)):

* K1: only TXD is ever driven.
* K2: every TXD edge comes a whole number of 16-tick bits after the previous one, so there's one bit grid for the whole frame.
* K3: after a lost arbitration, TXD stays recessive until reset.
* K4: once the transmitter reaches the acknowledge slot, TXD stays recessive until reset.

For the receiver ([`formal/fw_can_rx.sby`](../formal/fw_can_rx.sby)):

* R1: it never drives any pin.
* R2: every sample is 12 ticks after the start-of-frame edge, mod 16, and consecutive samples are 16 ticks apart.
* R3: it ends a frame only after seven recessive samples in a row (or right after a false start).
* R4: every byte it pushes holds exactly eight bits.

A proof can pass because its assumptions leave nothing to check, so there are two guards. A cover run shows the states the claims are about can be reached. For the transmitter, a lost arbitration is reached at step 25 and the acknowledge slot at step 141, on the fixed firmware too ([TX, 2026-12-01](../logs/fw_can_tx_cover_1201.log), [TX, first run](../logs/fw_can_tx_cover_1125.log)). For the receiver, a frame ends after seven recessive samples at step 129 ([RX](../logs/fw_can_rx_cover_1126.log)). And each property has a negative control, a one-instruction bug the same proof must reject. The transmitter has three: keep transmitting after a lost bit, make a bit one tick short, leave the acknowledge slot undriven. All fail as they should. The receiver has five, including driving TXD at the end of a frame and sampling one tick early, and all fail on the right rule. A sixth, with 17-tick bits, made the proof tool crash, so it's reported as inconclusive. A Python checker does reject it ([log](../logs/negctl_canrx_1126.log)).

## 5. Mutation testing

Mutation testing breaks the firmware on purpose, one instruction at a time, and checks that something notices. A script made 177 single-instruction changes ("mutants") to the transmitter, now 56 words (it was 186 mutants on the 59-word firmware before the dead end padding was removed on 2026-12-07). Current result, with the current tests (full run of all 177 on 2026-12-07: [table](fw_mutants_can_tx_1207.md), [log](../logs/fw_mutants_can_tx_1207.log)):

| what happened to the mutant | count | how we know |
|---|---|---|
| caught by the tests | **156** | the full run above |
| no difference the host can see on a legal bus (6 change the end-of-frame count) | 6 | RTL simulation of every pattern of the 12 bits after the frame ([end count](can_tx_endcount_equiv_1205.md)). Simulation, not proof |
| escapes the tests but fails the formal proof (acknowledge slot left undriven) | 1 | proof K4 rejects it ([negative control NC3](../logs/negctl_can_1201.log)) |
| no difference on the bus in simulation (8 only touch start-up: 6 start one tick later, 2 are identical; 3 make an output open-drain: 1 identical, 2 release the driver instead of driving recessive, same level with the TXD pull-up), **not proved** | 11 | RTL simulation of 40,960 cases each, resolved bus level and driver level compared ([start-up check](can_tx_startup_equiv_1210.md)); older written arguments in [PROTOCOLS.md](PROTOCOLS.md) |
| the final `halt` deleted or delayed (2 equivalent: the deleted one is the HALT padding the host loads; the delayed one is identical in simulation), and a one-tick delay after the final `push` (bytes identical, HALT status one tick later) (lines 79-80) | 3 | RTL simulation of 40,960 end-of-frame cases each ([tail check](can_tx_tail_equiv_1209.md)). Simulation, not proof |
| total | 177 | |

Removing the 3 padding words removed 9 mutants (3 padding, 6 padding timing) that had survived: 27 survivors became 21, and the 3 new ones are tail instructions, now triaged ([tail check](can_tx_tail_equiv_1209.md)). The killed count fell from 159 of 186 to 156 of 177 because there are fewer instructions to break, not because a test got weaker. No test was changed.

What mutation testing found that was real:

* **A test gap: losing arbitration on bit 8 of a byte.** The firmware has its own copy of the arbitration check for the last bit of each byte, and no test lost there. Two survivors of the first pass (127 of 186) pointed at it, and a test case was added ([first pass](fw_mutants_can_tx.md), [re-run](fw_mutants_can_tx_rerun.md)).
* **19 "harmless" sample-point mutants weren't harmless.** They move a read by one tick, which is invisible with a matched clock. Against a slightly wrong clock it isn't: `test_can_tx_clock_mismatch` (section 6) killed all 19 ([log](../logs/fw_mutants_can_tx_rerun_1129.log)).
* **An error flag at the end of the frame caught 5 more**, including one whose earlier "harmless" argument was wrong ([details](fw_mutants_can_tx_rerun_1130.md)).
* **A wrong "harmless" argument, found by the exhaustive check.** `set y 7` -> 8 was argued harmless, but simulating every end-of-frame pattern showed that after some lost arbitrations the host gets one extra byte (6 of 40 legal runs, [details](can_tx_eof_equiv_1203.md)). A test that checks the exact byte count now catches it ([log](../logs/can_tx_mutant_y8_1204.log)).

The same check showed that the end padding was dead code. **Removed on 2026-12-07** (59 -> 56 words): the proof, the cover, the three negative controls and the RTL and gate-level suites were re-run on the new firmware ([PLAN](../PLAN.md)); the table above is still the 59-word run of 2026-12-04, and the full mutation re-run on the 56-word firmware is in progress ([log](../logs/fw_mutants_can_tx_1207.log)).

**Receiver: 45 of 52 caught** ([first run, 42/52](fw_mutants_can_rx.md); [re-run after the clock-mismatch test](../logs/fw_mutants_can_rx_rerun_1127.log)); the 7 left are one that sets the end-of-frame count to 8, which proof R3 allows, and six that change only the padding or the return to idle.

The dated record of every run, with each survivor argument in full, is in [HISTORY.md](HISTORY.md#can-transmitter-mutation-testing-dated-record-moved-from-the-walk-through-on-2026-12-06). Older tables: [full run on the fixed firmware, 158/186](fw_mutants_can_tx_1201.md), [re-run 3](fw_mutants_can_tx_rerun_1130.md), [re-run 2](fw_mutants_can_tx_rerun_1129.md). Raw logs: [TX first pass](../logs/fw_mutants_can_tx.log), [TX re-run](../logs/fw_mutants_can_tx_rerun.log), [TX full run 2026-12-01](../logs/fw_mutants_can_tx_1201.log), [RX first pass](../logs/fw_mutants_can_rx.log).

## 6. The 75% sample point against a wrong clock

The 3 receiver mutants that moved the sample point by one tick passed every test, and the first triage called them harmless. With a matched clock they are. So `test_can_rx_clock_mismatch` was added, where the other node's clock is a little off and its rising edges arrive late. It passes with the node 0.4% fast, 1.7% slow, with every recessive edge a quarter of a bit late (4 ticks), and with 0.3% slow plus a 2-tick delay. A late sample point fails the 0.4% fast case and an early one fails the 1.7% slow case, so all three mutants are now killed. They weren't equivalent after all.

A sweep of the clock ratio on the unmodified firmware ([`logs/can_mismatch_sweep_1127.log`](../logs/can_mismatch_sweep_1127.log)) decodes every frame from 0.4% fast to 1.7% slow. At 2.0% slow, one of three frames comes through with a good CRC. These numbers are for short frames of about 50 to 60 bits. The receiver syncs on the start of the frame only, so a longer frame has less room. The sweep starts at 0.4% fast and never goes faster, so the fast-side limit is not measured.

The transmitter had 19 survivors of the same kind. It reads every bit back at 75%, and two of those reads depend on another node's clock: the acknowledge slot, which the other node drives, and the winner's frame after a lost arbitration. `test_can_tx_clock_mismatch` covers both. The chip's frame is still acknowledged and read back correctly when the acknowledging node is 0.4% fast, or when it releases the acknowledge 276 clocks (72% of a bit) late. After losing arbitration, the chip still receives a winner that is 0.4% fast or 1.2% slow with a good CRC, whether it lost on bits 1 to 7 of a byte or on bit 8. A sample point one tick late fails a fast case. One tick early fails the late-release or the slow case. The re-run killed all 19 ([log](../logs/fw_mutants_can_tx_rerun_1129.log)). The 72%-late release and the 1.2%-slow winner are boundary cases chosen to pin the sample point to the tick. They aren't typical bus conditions. On the unmodified firmware the winner fails at 1.3% slow ([sweep](../logs/can_tx_mismatch_sweep_1129.log)).

## 7. What it can't do

* It can't acknowledge other nodes' frames or send error frames. Both need the CRC computed on the chip in real time. The smallest fix is a 15-bit CRC register and three new variants of an existing no-op encoding. It is not implemented: that would be a hardware change, which is out of scope for this tapeout because the RTL is frozen and signed off at 8x4. The details are under *CAN scoping* in [`docs/PROTOCOLS.md`](PROTOCOLS.md).
* The host does the bit stuffing and the CRC.
* Retransmission is up to the host. Since 2026-12-01 the chip reads through end-of-frame bit 7 after an acknowledged frame, so the host sees a late error flag. An unacknowledged frame still ends at bit 5; the host resends that one anyway.
* Hard sync on the start of frame only, so the clock has to match the sender to a fraction of a percent.
* Extended 29-bit IDs weren't tested. The transmitter doesn't care, since the host builds the bits.
* TXD pull-up: the transmitter drives TXD push-pull for the whole frame, so the frame doesn't need one. A 10 kΩ pull-up to 3.3 V on TXD is assumed for when the pin is undriven (power-up, reset, monitor mode). Two harmless-by-simulation mutants (open-drain `out` on lines 41 and 66) are only harmless if it exists. Not checked on a board.
* The sample-point mutants (±1 tick) are already killed by the clock-mismatch test (2026-11-29). The remaining survivors don't move the sample point, so no new timing test was added on 2026-12-11.
* No hardware test.
* Sign-off and test runs are local, not CI. The GitHub Actions runs are blocked by the account's spending limit, so the same tools were run by hand ([`docs/LOCAL_HARDENING.md`](LOCAL_HARDENING.md)).
* The transmitter's clock-mismatch cases use short frames and an acknowledging node that hard-syncs on the start of frame, like the chip. The 1.2%-slow and 72%-late cases are at the edge of the window, not typical conditions.

## Reproduce

```
cd test && COCOTB_TEST_FILTER=test_can TESTMOD=test_protocols python run_cocotb.py
cd ../formal && sby -f fw_can_tx.sby prove && sby -f fw_can_rx.sby prove
```

The negative controls are in [`logs/negctl_can_1125.sh`](../logs/negctl_can_1125.sh) and [`logs/negctl_canrx_1126.sh`](../logs/negctl_canrx_1126.sh).
