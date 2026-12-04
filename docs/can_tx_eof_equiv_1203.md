# End-of-frame check of the 4 new can_tx survivors (2026-12-03)

After the 2026-12-01 end-of-frame fix, 4 mutants that used to be caught survived the full mutation run
(158/186, [table](fw_mutants_can_tx_1201.md)). On 2026-12-02 they were argued equivalent unless the bus goes
dominant just after the frame. This page checks that claim by simulation. It is not a formal proof.

**Result:** 3 of the 4 give the same host-visible output as the real firmware on every end-of-frame pattern
that a correct bus allows. The 4th (`set y 7` -> 8) does **not**: after some lost arbitrations the host gets
one extra byte. The 2026-12-02 argument was wrong for that one, so it is a test gap, not an equivalent mutant.

## Method

[`tools/can_tx_eof_equiv.py`](../tools/can_tx_eof_equiv.py) runs the real core (`src/pe_core.v`, Icarus
Verilog) five times side by side: the firmware, the 4 survivors, and a control that undoes the fix
(`set y 7` -> 6, which the tests kill). Line 78 deleted and line 78 made a `nop` assemble to the same program
(the line has a label, so "deleted" leaves `eof: nop`), so one core covers both.

* Every core gets the same host input and its own bus: RXD = its own TXD AND the other node.
* 10 frames: 2 where the chip wins, and 8 where another node with a lower ID wins and the chip receives
  its frame. The 8 winners are picked so the end of the frame falls on all 8 bit positions within a byte.
* After the CRC delimiter of the frame on the bus, all 4096 levels of the next 12 bits are tried: ACK slot,
  ACK delimiter, end-of-frame (EOF) bits 1-7, intermission bits 1-3. 40,960 runs.
* Compared: the bytes the host reads from the RX FIFO (it reads until HALT), FLAG and the final pin
  levels. When each byte arrives and when the core halts are counted separately.
* Sanity checks on the real firmware in every run: when the chip wins, its readback equals what it sent
  and the ACK bit matches the pattern; when it loses, FLAG is set.
* Tick = 1 clock (clkdiv 0). A fixed clkdiv only stretches time evenly (core property R2).

Patterns are sorted by what the CAN standard allows after a frame:

| class | bits | patterns |
|---|---|---|
| legal | ACK delimiter, EOF 1-7, intermission 1-2 recessive; ACK slot and intermission 3 free (a dominant intermission 3 bit starts the next frame) | 4 per frame, 40 runs |
| overload flag | ACK delimiter and EOF recessive, dominant in intermission 1 or 2 | 12 per frame, 120 runs |
| error flag | dominant somewhere in the ACK delimiter or EOF 1-7 (an error flag, or a broken bus) | 4080 per frame, 40,800 runs |

## Results

Runs where the host-visible output differs from the real firmware:

| mutant | legal | overload flag | error flag | timing (legal runs, output equal) |
|---|---|---|---|---|
| line 78 `jmp x-- pad` deleted / `nop` (2 mutants, one program) | **0 / 40** | 38 / 120 | 282 / 40,800 | last byte arrives a few clocks earlier in 34 / 40 |
| line 81 `in RXD msb` deleted | **0 / 40** | 38 / 120 | 282 / 40,800 | same in 40 / 40 |
| line 71 `set y 7` -> 8 | **6 / 40** | 68 / 120 | 4,813 / 40,800 | halts one bit later |
| control: line 71 `set y 7` -> 6 (the bug before the fix) | 8 / 40 | 44 / 120 | 5,604 / 40,800 | |

Raw numbers: [`logs/can_tx_eof_equiv_1203.json`](../logs/can_tx_eof_equiv_1203.json); run log
[`logs/can_tx_eof_equiv_1203.log`](../logs/can_tx_eof_equiv_1203.log) (about 4 minutes on 8 cores, 21:27-21:31 CST).

**Padding (line 78, line 81): equivalent on a legal bus, in these 10 frames.** They only differ when the bus
is dominant within about 2 bits after the engine's last sample. For an ACKed frame that is intermission bits
1-2, which only an overload flag uses. For example, an overload flag at intermission bit 1 after an ACKed
frame: the real firmware's last byte is `c0`, the mutants' is `ff`. Error flags differ in the same way when
they land in that window (282 of 40,800; for example a flag starting at EOF bit 4 after a lost arbitration to a frame nobody acknowledged).
Before the fix the window covered EOF bit 7, which is why the tests used to catch these.

**`set y 7` -> 8: not equivalent.** It is equal in all 8 legal runs where the chip wins (the frame end is
always on a byte boundary there). In 6 of the 32 legal runs where the chip lost arbitration, the frame's
8th recessive bit is the last bit of a byte. The mutant then pushes that byte and one more, so the host
reads one extra byte after the frame (`ff`, or `fe` if the next frame starts at intermission bit 3). That
happened for 3 of the 8 byte alignments. No test has a lost arbitration with that alignment and a check
on the byte count, so a test can catch it.

**Control:** undoing the fix differs in 8 of the 40 legal runs (it drops the last byte of an ACKed
frame), so the check does see a real end-of-frame change.

## What this does and doesn't show

* It covers 10 frames and every 12-bit end pattern for them, not every possible frame. It is a simulation
  of the real RTL, not a proof.
* The official mutation score is still **158/186**. The 3 padding mutants are listed as "shown equivalent
  on a legal bus by simulation", next to the score, not taken out of it.
* Next: add a lost-arbitration case whose frame ends on a byte boundary and check the exact byte count.
  That should kill `set y 7` -> 8 (159/186). It's a test-only change and needs an RTL run.
* The same script can be pointed at the 4 older survivors that change the count after a lost arbitration
  (`set y 6` -> 5 or 7 at lines 36 and 55). Their argument is also about bit runs, so it is worth checking the
  same way.
