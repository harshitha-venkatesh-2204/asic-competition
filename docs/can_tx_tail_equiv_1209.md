# The 3 tail survivors of the 56-word can_tx (2026-12-09)

After the dead end padding was removed (2026-12-07), the full mutation run left 3 new survivors at the very end of
`firmware/can_tx.pe` (`eof: push` and `halt`, lines 79-80). This page triages them. Simulation of the real RTL, not a formal proof.
The mutation score stays **156/177** (no test changed).

| mutant | host-visible result vs the real firmware (40,960 runs each) | verdict |
|---|---|---|
| line 80 `halt` deleted | identical bytes, flag, pins **and timing** in all 40,960 runs | **equivalent.** Word 56 is then the HALT padding that the host loads in every unused word (`test_protocols.py` pads to 64 words with `0xE000`; `tools/fw2hex.py` does the same for the proofs). The tool asserts the two programs are the same 64 words |
| line 80 `halt` -> `halt [1]` | identical in all 40,960 runs, timing included | **equivalent in simulation.** The delay slot comes after the instruction, and a halted core never moves again (core property R3, proved) |
| line 79 `push` -> `push [1]` | identical bytes, flag and pins in all 40,960 runs; the HALT status rises **one tick (clkdiv + 1 clocks) later** in every run | **harmless, argued.** The byte is pushed at the same time. The host reads until the RX FIFO is empty and HALT is set, so the only effect is one tick of latency at the end of a frame |
| control: line 72 `set y 7` -> 6 (the test suite kills it) | differs in most legal patterns | the check can see a real change |

Method: `SET=tail tools/can_tx_eof_equiv.py` (same scenarios as the [2026-12-03 check](can_tx_eof_equiv_1203.md): 10 frames, 2 won and 8 lost arbitrations, all 8
frame-end alignments, x all 4096 levels of the 12 bits after the CRC delimiter = 40,960 runs on 8 cores, 21:28-21:41 CST). Log
[`logs/can_tx_tail_equiv_1209.log`](../logs/can_tx_tail_equiv_1209.log), data [`logs/can_tx_tail_equiv_1209.json`](../logs/can_tx_tail_equiv_1209.json).

Note: the `SET=eof` and `SET=endcount` modes of that tool refer to line numbers of the old 59-word firmware. To reproduce the
2026-12-03 and 2026-12-05 runs check out the commit of that date.

Where this leaves the 21 survivors of the 56-word firmware: 8 start-up and 3 open-drain (argued harmless), 6 end-of-frame count (equivalent in
simulation), 1 rejected by the proof (K4), and now 2 tail mutants equivalent plus 1 harmless one-tick latency.
