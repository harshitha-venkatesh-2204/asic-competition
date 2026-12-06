# Walk-through: putting CAN on a chip that was never designed for it

## In one minute

* **The idea:** the chip has no CAN hardware and no CRC logic, yet a 59-word program turns it into a CAN 2.0A transmitter that can lose arbitration cleanly, and a 16-word program into a listen-only receiver. The host does the bit stuffing and the CRC.
* **The evidence:** a two-node bus model written from ISO 11898-1 acknowledges only good frames; all six CAN tests pass on RTL (the first five also at gate level); unbounded proofs K1-K4 (transmitter) and R1-R4 (receiver) run the real firmware on the real core; mutation testing catches 162 of 186 transmitter changes and 45 of 52 receiver changes.
* **The lesson:** mutants first judged harmless turned out to matter once the other node's clock was a little off. A wrong-clock test now catches all of them (section 6), and an error flag during the end of frame caught 5 more (section 5).
* **The limit:** no acknowledging other nodes' frames and no error frames, because those need a CRC computed on the chip (section 7).

Sections: [1 what the chip can do](#1-what-the-chip-can-and-cant-do) · [2 firmware](#2-the-firmware) · [3 bus model and tests](#3-the-other-end-of-the-bus) · [4 proofs](#4-proofs) · [5 mutation testing](#5-mutation-testing) · [6 wrong clock](#6-the-75-sample-point-against-a-wrong-clock) · [7 limits](#7-what-it-cant-do) · [reproduce](#reproduce)

This page follows one protocol from start to finish. CAN is the hardest one on the core, and it shows each step of the method: decide what the chip can do, write the firmware, test it against a model of the other end, prove the properties that matter, and break the firmware on purpose to see whether the checks notice.

The firmware, test bench and proofs on this page were written by Grok Bot, the AI assistant I worked with. The README says who did what.

CAN (Controller Area Network) is the bus in cars. Every node can talk, and when two start at the same moment the one with the lower ID wins, with no collision and no lost frame. The chip never had CAN in mind. The core has eight opcodes and four-deep FIFOs, and nothing in it computes a CRC.

## 1. What the chip can and can't do

A CAN node has to hold an exact bit time, read back what it's sending to detect arbitration loss, insert stuff bits, compute a 15-bit CRC and drive an acknowledge. The instruction set has no XOR, so the CRC can't be computed on the chip. The job splits instead. The host builds the whole frame, stuffing and CRC included, and the chip sends it on a fixed bit grid and watches the bus the entire time. That gives a transmitter that can lose arbitration cleanly, and a receiver that listens without ever driving a pin.

The clock divider is 23 at 48 MHz, so a tick is 0.5 µs and a bit is 16 ticks, 8 µs, which is 125 kbit/s. The chip changes its output at tick 0 and reads the bus at tick 12, three quarters of the way through the bit.

## 2. The firmware

The transmitter is 59 words ([`firmware/can_tx.pe`](../firmware/can_tx.pe)) and the listen-only receiver is 16 ([`firmware/can_rx.pe`](../firmware/can_rx.pe)). Arbitration needed no new instruction. After sending each bit, the transmitter checks what it sent, then reads the bus:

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
* `test_can_tx_end_of_frame` makes the end of the frame matter. Another node flags an error at end-of-frame bit 6, and the chip's readback must show it, so the host knows to retransmit. The same flag at bit 7 must show too: the standard makes a frame valid for its transmitter only after bit 7. Until 2026-12-01 the chip stopped reading at bit 6 and missed it; a one-instruction firmware fix (below) closed that. And the chip loses arbitration early to an ID with five recessive bits in a row, which it must not mistake for the end of a frame.

All six pass on the RTL with the fixed firmware (whole suite 21/21, [RTL log](../logs/test_protocols_rtl_1201.log), 2026-12-01). They also pass on the gate-level netlist (suite 21/21, [gate-level log](../logs/test_protocols_gl_1201.log), 2026-12-01).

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

A script made 186 single-instruction changes to the transmitter and ran each against the tests. 127 were caught on the first pass. Two of the survivors pointed at a real hole in the tests: nothing made the chip lose arbitration on the eighth bit of a byte, where the firmware has its own copy of the check. A test case for it was added. A re-run of the 59 survivors killed 9 more (136 of 186). Of those 50 survivors, 19 moved a sample point by one tick. The clock-mismatch test in section 6 killed all 19, plus 2 more (157 of 186).

Eight of the 29 left changed how many recessive bits end a frame (6 or 8 instead of 7). With a quiet bus that makes no difference, so `test_can_tx_end_of_frame` puts something on the bus during the end of frame. It killed 5 more, so **162 of 186** were caught on the old firmware ([details](fw_mutants_can_tx_rerun_1130.md)). One stopped a bit early and missed the error flag. One, after an early arbitration loss, ended the frame inside the winner's ID. Its earlier "harmless" argument was wrong. Three dropped the padding that the new case needs.

Of the 24 that remain, one (an undriven acknowledge slot) escapes the tests but fails the proof. 4 change the count after a lost arbitration and are argued equivalent: the next dominant bit resets the count, and bit stuffing never allows the 6 recessive bits in a row that would end the frame first. 2 change the count only for a frame nobody acknowledged, which the host must resend anyway. The other 17 are argued harmless, not proved: 6 only change the timing of the padding, 8 only touch start-up, and 3 make an output open-drain, which gives the same bus level.

**Current score, on the fixed firmware: 159 of 186** (158 in the full run below, plus 1 caught by the test added on 2026-12-04, described after the check). The 2026-12-01 end-of-frame fix changed the firmware, so all 186 mutants were run again from scratch, not just the old survivors ([table](fw_mutants_can_tx_1201.md), [log](../logs/fw_mutants_can_tx_1201.log)). All 24 old survivors still survive. Undoing the fix (`set y 7` back to 6) is caught. 4 mutants that were caught before now survive, and the score drops from 162 to 158. That was expected for 3 of them; the 4th turned out to be a test gap (checked below):

* 3 remove the padding at the end (`jmp x-- pad` deleted or made a no-op, `in RXD msb` in the pad loop deleted). `push` does not clear the input shift register, so the byte it pushes is always the last 8 bits sampled. Since the fix, an acknowledged frame (and a frame with a late error flag) ends with 8 recessive bits in a row, so that byte is `0xFF` with or without padding. Before the fix the run was 7 bits, the eighth bit could be dominant, and the padding mattered. The padding only differs if the bus goes dominant within about 22 ticks after the last sample, which is the first two bits of the gap between frames (an overload flag). For a frame nobody acknowledged (7 recessive bits), the top bit of the last byte becomes the read-back CRC delimiter instead of one pad sample; both are recessive on a correct bus. Argued equivalent on any bus without an overload flag or a form error, not proved.
* 1 makes the end 9 recessive bits instead of 8 (`set y 7` -> 8). The extra bit is the first bit of the gap between frames, which is always recessive unless another node sends an overload flag. Argued equivalent on the same terms; the 2026-12-03 check below shows that was wrong.

**Checked on 2026-12-03** ([details](can_tx_eof_equiv_1203.md)). A script ran the real core five times side by side, the firmware and these 4 mutants, on 10 frames: 2 the chip wins and 8 it loses, picked so the end of the frame falls on every bit position within a byte. After each frame it tried all 4096 levels of the next 12 bits. That's 40,960 runs. The padding mutants give the host exactly the same bytes as the firmware on every pattern a correct bus allows (0 of 40 differ), and differ only when an overload or error flag lands just after the end. So for those 3 the argument holds, shown by simulation, not proved. The `set y 7` -> 8 argument was wrong. After a lost arbitration where the frame's 8th recessive bit is the last bit of a byte, the mutant pushes one extra byte (6 of 40 legal runs). A test with that alignment that checks the byte count should catch it.

**Closed on 2026-12-04.** `test_can_tx_end_of_frame` has a new case: the chip (0x7F0, data 01 02) loses to 0x730 (data 0F F0), and the frame's 8th recessive bit is bit 63 of the readback, the last bit of byte 8. The test now checks the exact byte count after every lost arbitration (the engine must stop on the byte that holds the 8th recessive bit), not just that the winner's frame decodes. The real firmware passes (8 bytes); `set y 7` -> 8 fails it with 9 bytes, so it is caught ([log](../logs/can_tx_mutant_y8_1204.log)). Undoing the fix (`set y 7` -> 6) is still caught by all 4 CAN TX tests ([log](../logs/can_tx_mutant_y6_control_1204.log)). The tests only got stricter, so every mutant caught before is still caught: **159 of 186**. The full re-run of all 186 mutants against the new test confirmed it: 159 of 186 ([table](fw_mutants_can_tx_1204.md), [log](../logs/fw_mutants_can_tx_1204.log)).

**Checked on 2026-12-05** ([details](can_tx_endcount_equiv_1205.md)). The same script, now with 8 cores, checked the 6 older survivors that start the end-of-frame counter at 5 or 7 instead of 6 (4 after a lost arbitration, on bits 1-7 or on bit 8 of a byte, and 2 at the acknowledge slot), on 18 frames x 4096 end patterns = 73,728 runs. The 4 lost-arbitration mutants give exactly the same bytes and timing as the firmware in every run, even with error flags: bit stuffing makes a dominant bit reset the counter long before it could run out. The 2 acknowledge-slot mutants give the same bytes on every legal pattern and differ only for a frame nobody acknowledged, with an error flag in EOF bit 5 or 6. So the argument holds for all 6, shown by simulation, not proved. The score stays 159 of 186.

So the padding is now dead code: removing it would save 3 of the 59 words. That's a firmware change, so it waits for a night when the proof, the mutation run and the gate-level suite can all be re-run.

The remaining 27: 1 undriven acknowledge slot (fails the proof), 4 + 2 end-of-frame count after a lost arbitration or for an unacknowledged frame and 3 end-of-frame padding cases from the fix (all 9 shown equivalent on a legal bus by simulation, 2026-12-03 and 2026-12-05), 6 padding timing, 8 start-up, 3 open-drain. None is proved equivalent; the arguments are written out in [PROTOCOLS.md](PROTOCOLS.md).

For the receiver, **45 of 52** are caught. The last 7 are one that sets the end-of-frame count to 8, which R3 allows, and six that change only padding or the return to idle. The 3 that changed the sample point survived the first run, and I'll come back to them.

The tests, mutation scores and survivor lists: [`docs/fw_mutants_can_tx_1204.md`](fw_mutants_can_tx_1204.md) (latest TX, full run, 159/186), [`docs/fw_mutants_can_tx_1201.md`](fw_mutants_can_tx_1201.md) (full run on the fixed firmware), [`docs/fw_mutants_can_tx_rerun_1130.md`](fw_mutants_can_tx_rerun_1130.md), [`docs/fw_mutants_can_tx_rerun_1129.md`](fw_mutants_can_tx_rerun_1129.md), [`docs/fw_mutants_can_tx_rerun.md`](fw_mutants_can_tx_rerun.md), [`docs/fw_mutants_can_rx.md`](fw_mutants_can_rx.md). Raw logs: [TX first pass](../logs/fw_mutants_can_tx.log), [TX re-run](../logs/fw_mutants_can_tx_rerun.log), [RX first pass](../logs/fw_mutants_can_rx.log), [RX re-run](../logs/fw_mutants_can_rx_rerun_1127.log), [TX re-run 2](../logs/fw_mutants_can_tx_rerun_1129.log), [TX re-run 3](../logs/fw_mutants_can_tx_rerun_1130.log), [TX full run 2026-12-01](../logs/fw_mutants_can_tx_1201.log).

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
* No hardware test.
* Sign-off and test runs are local, not CI. The GitHub Actions runs are blocked by the account's spending limit, so the same tools were run by hand ([`docs/LOCAL_HARDENING.md`](LOCAL_HARDENING.md)).
* The transmitter's clock-mismatch cases use short frames and an acknowledging node that hard-syncs on the start of frame, like the chip. The 1.2%-slow and 72%-late cases are at the edge of the window, not typical conditions.

## Reproduce

```
cd test && COCOTB_TEST_FILTER=test_can TESTMOD=test_protocols python run_cocotb.py
cd ../formal && sby -f fw_can_tx.sby prove && sby -f fw_can_rx.sby prove
```

The negative controls are in [`logs/negctl_can_1125.sh`](../logs/negctl_can_1125.sh) and [`logs/negctl_canrx_1126.sh`](../logs/negctl_canrx_1126.sh).
