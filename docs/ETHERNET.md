# 10 Mbit Ethernet: what this chip can and can't do

Short version: ProtoEmu can make the link pulses that tell a 10BASE-T switch a cable is plugged in, and it can send auto-negotiation bursts with any 16-bit code word. It can't send an Ethernet frame. The reason is arithmetic, not effort, and it's below.

## What runs: `firmware/eth_link.pe` (37 words)

Written on 2026-12-13, about five weeks after the hardware froze. The core has no idea what Ethernet is; this is one more program.

* **Link pulses (IEEE 802.3 clause 14).** With nothing in the TX FIFO, the program sends one pulse on TD+ (P0), then waits about 16 ms, forever. At `clkdiv = 4` (48 MHz) a tick is 104.2 ns, so one `set pin` high followed by one `set pin` low is one pulse of the right width. The 16 ms wait is two nested loops: `x` counts 128 x 16 ticks, `y` repeats that 75 times.
* **Auto-negotiation bursts (clause 28).** Push two bytes (the link code word, low byte first) and the next pulse slot becomes a fast link pulse burst instead: 17 clock pulses 125 µs apart, with a data pulse 62.5 µs after a clock pulse for each 1 bit. Stop pushing and it drops back to plain link pulses.
* TD- (P1) is held low the whole time, so idle is 0 V across the pair.

Measured in RTL simulation ([log](../logs/test_eth_rtl_1213.log), 2026-12-13), against a pulse model written from the 802.3 timing numbers, not from the RTL:

| check | 802.3 window | simulated |
|---|---|---|
| link pulse interval | 16 ± 8 ms | 16.017 ms, every interval |
| pulse width | about 100 ns (model accepts 80 to 150 ns) | one tick, 104.2 ns |
| FLP clock-to-clock | 125 ± 14 µs | passes for every pulse |
| FLP clock-to-data | 62.5 ± 7 µs | passes for every pulse |
| FLP burst length | 2 ms nominal | 1,985.3 µs |
| code words 0x0021 and 0xA5C3 | decode to the same 16 bits | both match |

The same two tests also pass at gate level on the synthesized netlist (Yosys, IHP sg13g2 cells), 2/2 ([log](../logs/test_eth_gl_1213.log), 2026-12-13). Not yet run on the placed-and-routed netlist.

A negative control (each 62.5 µs wait stretched to about 77 µs) has to fail the burst test: [log](../logs/test_eth_negctl_1213.log).

How long it took: the AI assistant wrote the program and the 802.3 pulse model in one sitting on 2026-12-13, under an hour from reading the timing tables to a passing run. The firmware passed on its first simulation run; the time went into the test model.

### What is not shown

* No switch has seen these pulses; there is no chip or FPGA yet. A switch that hears link pulses but no bursts should bring the link up at 10BASE-T half duplex ("parallel detection", clause 28). That is the expected behaviour, not a measured one.
* The pins are 3.3 V logic. A real cable needs a resistor network and an Ethernet magnetics module (a Pmod), and 802.3 specifies a pulse shape, not just a width. That network isn't designed here.
* The chip can't hear the link partner (no receive comparator), so it can't finish auto-negotiation by itself: acknowledging the partner's word needs the partner's word. A host could set the Acknowledge bit blind after a few bursts; that hasn't been tried.
* No formal proof for this firmware yet. Mutation testing (simulation, `tools/fw_mutants.py` against `test_eth`): **79 of 125 mutants killed, 46 survived**. The first run killed 75/125 ([report](fw_mutants_eth_link.md), log `logs/fw_mutants_eth_link_1213.log`), but it used the test from before PR #65 added the output-enable checks. The 50 survivors, and only those, were then re-run against the current test: 4 more killed ([report](fw_mutants_eth_link_rerun.md), log `logs/fw_mutants_eth_link_rerun_1213.log`). Of the 46 survivors, 31 change a delay by one tick, 12 change a loop count by one, 2 delete an instruction and 1 flips a bit order. The test checks pulse width and spacing within the tolerances in the table above, so small timing changes can pass it. The survivors have not been triaged one by one; treat them as open gaps, not as proved harmless.

## Why a full 10BASE-T frame doesn't fit

A 10BASE-T frame is Manchester coded: 10 Mbit/s of data becomes 20 million half-bits per second, one every 50 ns.

1. **The host can't feed it.** Frame bytes come from the host over the SPI port, which runs at most at clk/8: 6 Mbit/s at 48 MHz, 7.5 Mbit/s at 60 MHz. The wire needs 10 Mbit/s for the whole frame (at least 64 bytes after the preamble). The TX FIFO is 4 bytes, so it empties after about 3 µs of a frame that lasts at least 51 µs. The 64-word program memory can't hold a frame either.
2. **The core is too slow for the line code.** A 50 ns half-bit is 2.4 clocks at 48 MHz (3 at 60 MHz). One instruction takes at least one clock, and each data bit needs an `out`, an inverted copy for the second half, and a loop jump, plus a refill every 8 bits. That is more instructions than there are clocks.

Either reason alone rules it out on the frozen hardware. The fix would be a hardware change (a Manchester mode on `out` and a faster host link, or an on-chip frame buffer). That is outside this tapeout; see the RTL options in `PLAN.md`.
