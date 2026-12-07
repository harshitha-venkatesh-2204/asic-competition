# End-of-frame count check of the 6 older can_tx survivors (2026-12-05)

Six transmitter mutants change the start value of the recessive-run counter (`set y 6` -> 5 or -> 7) and
survive every test. Since 2026-11-30 they were **argued** harmless ([dated record, moved from the walk-through to HISTORY on 2026-12-06](HISTORY.md#can-transmitter-mutation-testing-dated-record-moved-from-the-walk-through-on-2026-12-06)).
This page checks that argument by simulation of the real RTL. It is not a formal proof.

**Result:** the argument holds for all 6 on every bus pattern a correct CAN bus allows. Not a test gap.
The mutation score stays **159/186** (full re-run of all 186 on 2026-12-04 confirmed it:
[table](fw_mutants_can_tx_1204.md), [log](../logs/fw_mutants_can_tx_1204.log)).

| mutant (`firmware/can_tx.pe`) | where the counter starts | host-visible output vs the real firmware |
|---|---|---|
| line 36 `set y 6` -> 5, -> 7 | lost arbitration on bits 1-7 of a byte | **identical in all 73,728 runs**, bytes and timing, even with error or overload flags |
| line 55 `set y 6` -> 5, -> 7 | lost arbitration on bit 8 of a byte | **identical in all 73,728 runs**, bytes and timing, even with error or overload flags |
| line 63 `set y 6` -> 5 | ACK slot of the chip's own frame | same bytes on every legal and overload pattern (only the halt time moves); differs in 64 of 8,160 error patterns, all with an error flag starting at EOF bit 5 |
| line 63 `set y 6` -> 7 | ACK slot of the chip's own frame | same bytes on every legal and overload pattern (only the halt time moves); differs in 32 of 8,160 error patterns, all with an error flag starting at EOF bit 6 |
| control: line 71 `set y 7` -> 6 (undoes the 2026-12-01 fix; the tests kill it) | receive loop | differs on legal patterns (8/64 lost, 4/8 won), so the check can see a real change |

Why: after a lost arbitration the chip is receiving the winner's frame, and bit stuffing never allows more
than 5 equal bits in a row, so a dominant bit always resets the counter (line 71) long before 6, 7 or 8
recessive bits could end the frame. The start value never matters. At the ACK slot the counter only matters
when nobody acknowledged the frame (ACK slot recessive). Then the mutants stop one bit earlier or later
(EOF bit 4 or 6 instead of 5), and the only visible difference is whether an error flag in that one bit is
read back. A frame nobody acknowledged is an ACK error that the host must resend anyway.

## Method

[`tools/can_tx_eof_equiv.py`](../tools/can_tx_eof_equiv.py) with `SET=endcount` (the 2026-12-03 tool,
extended to any number of cores; the default set still reproduces the 2026-12-03 result). It runs the real
core (`src/pe_core.v`, Icarus Verilog) 8 times side by side: the firmware, the 6 mutants and the control.

* 18 frames: 2 the chip wins; 8 where 0x7F0 [01 02] loses on bits 1-7 of a byte (line 36); 8 where 0x7FF [55]
  loses on bit 8 of a byte (line 55). In each group of 8 the frame end falls on all 8 bit positions of a byte.
* After the CRC delimiter, all 4096 levels of the next 12 bits (ACK slot, ACK delimiter, EOF 1-7,
  intermission 1-3): 73,728 runs, about 12 minutes on 8 cores.
* Compared: every byte the host reads, FLAG and final pin levels; byte arrival times and halt time separately.
* Reachability control ([`tools/can_tx_endcount_reach.py`](../tools/can_tx_endcount_reach.py),
  [log](../logs/can_tx_endcount_reach_1205.log)): with `set y 6` -> 0, lines 36 and 55 change the host bytes
  in 4 of their 8 frames each, so both lines really run in these frames. Line 63 -> 0 changes only the halt
  time on these patterns, as the argument above predicts.

Raw results: [`logs/can_tx_endcount_equiv_1205.log`](../logs/can_tx_endcount_equiv_1205.log),
[`logs/can_tx_endcount_equiv_1205.json`](../logs/can_tx_endcount_equiv_1205.json).

## Limits

* Simulation of 18 frames, not a proof. Arbitration is lost in the ID field only (the legal case); a node that
  loses later (a bit error in the data) is not covered.
* 1 tick = 1 clock (clkdiv 0); the other node uses the chip's clock exactly.
