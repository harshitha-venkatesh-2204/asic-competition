# The 8 start-up and 3 open-drain survivors of the 56-word can_tx (2026-12-10)

Until now these 11 survivors of `firmware/can_tx.pe` were only argued harmless in words. This page checks them by simulation of the real RTL
(`src/pe_core.v`, iverilog), with the same scenarios as the [2026-12-03](can_tx_eof_equiv_1203.md) and [2026-12-09](can_tx_tail_equiv_1209.md) checks.
Simulation, not a formal proof. The mutation score stays **156/177** (no test, firmware or RTL change).

Every mutant ran side by side with the real firmware on 40,960 runs (2 won and 8 lost arbitrations, all 8 frame-end alignments, x all 4096 levels of the
12 bits after the CRC delimiter). Compared per run: RX bytes, FLAG, final pins, and, new in this check, a hash of the **resolved TXD bus level** and of the
**output-enable (driver) level** at every clock from the core's own SOF until it halts. TXD is modelled with the pull-up the design assumes
(`bus = oe ? out : 1`), so "same bus level" means the level a transceiver would see.

| mutant (line) | bytes, FLAG, pins | bus trace | driver trace | halt time | verdict |
|---|---|---|---|---|---|
| 24 `set pin TXD 1 [1]` | identical, 40,960/40,960 | identical | identical | **+1 tick** | start of frame one tick later, nothing else. Harmless |
| 25 `set oe TXD 1 [1]` | identical | identical | identical | +1 tick | same |
| 26 `pull [1]` (N-1 byte) | identical | identical | identical | +1 tick | same |
| 27 `movy [1]` | identical | identical | identical | +1 tick | same |
| 28 `pull [1]` (first byte) | identical | identical | identical | +1 tick | same |
| 29 `set x 6 [1]` | identical | identical | identical | +1 tick | same |
| 25 `set oe TXD 1` deleted | identical | identical | identical | **identical** | equivalent in simulation (the first `out` drives the pin anyway; the timing is the same here because the core waits for the TX FIFO in the next `pull`) |
| 25 `set oe TXD 1` -> `set oe TXD 0` | identical | identical | identical | identical | same |
| 30 `out TXD msb [9]` -> `od` | identical | identical | identical | identical | equivalent in simulation (first bit is SOF = dominant, which open-drain drives actively) |
| 66 `out TXD msb` -> `od` | identical | identical | **differs in 8,192 of 40,960** (the 8 lost-arbitration frames where the line is released in that output) | identical | the line is released instead of driven recessive; with the pull-up the bus level is the same |
| 41 `out TXD msb` -> `od` | identical | identical | differs in 40,960/40,960 (final pin state: released instead of driven recessive) | identical | same: only the driver (not the bus) differs |
| control: 72 `set y 7` -> 6 (the tests kill it) | differs in 40,896 | differs | differs | 16-256 clocks earlier | the check can see a real change |

Reading it: **the 6 delay mutants change only when a frame starts, by one tick (clkdiv + 1 clocks = 0.5 us here).** The bytes, FLAG, resolved bus and driver
levels are identical from SOF on, so a one-tick later start is not visible to the host or to a CAN node (SOF can start any time while the bus is idle).
The 2 line-25 mutants and open-drain line 30 are identical in every observable, timing included. The 2 open-drain mutants on lines 41 and 66 differ only in
whether the driver is released or driving a recessive bit, which is the same level **only if the board has a pull-up on TXD** (many CAN transceivers have an internal TXD pull-up, but
this repo does not document one for the chosen part: **an assumption to confirm on the board**). They are *not* equivalent in an electrical sense, which is why they stay in the "argued, not proved" column.

Method: `SET=startup tools/can_tx_eof_equiv.py` (8 cores, 21:37-21:57 CST, [`logs/can_tx_startup_equiv_1210.log`](../logs/can_tx_startup_equiv_1210.log),
data [`logs/can_tx_startup_equiv_1210.json`](../logs/can_tx_startup_equiv_1210.json)). A first run (21:19-21:34) hashed the trace for a fixed number of clocks and so
showed the 1-tick shift as a difference; the hash now stops at HALT, and the numbers above are from the second run. Limit of the method: the host model
feeds the TX FIFO right after reset; a host that pre-fills the FIFO would show line 25 deleted one tick *earlier*, which is the same kind of shift.

Where this leaves the 21 survivors: 11 start-up/open-drain now checked by simulation (9 identical or one-tick shifted, 2 driver-only open-drain with the bus level
identical), 6 end-of-frame count, 3 tail (all simulation), and 1 rejected by proof K4. None proved.
