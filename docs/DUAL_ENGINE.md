# Two engines (added 13 December 2026)

Until 13 December the chip had one protocol engine, and the hardware had not changed since 2 November. On 13 December Harshitha decided to spend some of the unused area on a second engine, because the contest FAQ calls running protocols at the same time "a plus" and says designs that make the most of the 8x4 area are favoured. The layout was only 20.5 % full.

So the story changes: the first engine was frozen on 2 November, and six protocols were added to it as firmware afterwards. The second engine is a hardware change made on 13 December. Everything that ran on the old chip runs unchanged on engine 0.

## What engine 1 is

An exact second copy of `pe_core.v`: its own 64-word program memory (128 words since the 13 December memory change), 4-deep TX and RX FIFOs, clock divider and run/reset/clear control. It runs any firmware in `firmware/` with no change. It has no watchdog, and its violation and fuzz counters aren't readable (monitor and fuzz features stay on engine 0).

## How the host uses it

Two new SPI commands. Both reset to 0, and with both at 0 the chip behaves exactly like the one-engine chip.

| command | bytes | meaning |
|---|---|---|
| `0x0F` | e | engine select. e[0] = 1 sends `0x80\|a` (load), `0x40\|a` (read back), `0x01` (divider), `0x02` bits 0 to 2 (run, reset, clear), `0x03` (push), `0x04` (pop) and `0x05` (status) to engine 1 |
| `0x10` | m | pin owner mask. Bit i = 1 gives uio[i] (output value and output enable) to engine 1; 0 leaves it with engine 0 |

Both engines always see all eight pins as inputs, so one can watch a pin the other drives. USB mode and MONITOR mode still take over the pins after the owner mask, as before. MONITOR (`0x02` bit 3) is only written while engine 0 is selected. The `uo_out` status pins still show engine 0.

Because every firmware names its pins with `.pin` lines, moving a protocol to other pins is a one-line change. The concurrency test does that: it runs the unmodified `ws2812.pe` with `.pin DIN 4` on engine 1 while `uart_tx.pe` runs on engine 0.

## Evidence

RTL simulation (cocotb on Icarus), on the dual-engine RTL, branch `rtl/dec13-dual-engine`:

| suite | result | log |
|---|---|---|
| engine | 23/23 | [`logs/dual_rtl_test.log`](../logs/dual_rtl_test.log) |
| protocols (all 9 firmware protocols) | 21/21 | [`logs/dual_rtl_test_protocols.log`](../logs/dual_rtl_test_protocols.log) |
| Ethernet link pulses (merged from master) | 2/2 | [`logs/dual_rtl_test_eth.log`](../logs/dual_rtl_test_eth.log) |
| USB | 9/9 | [`logs/dual_rtl_test_usb.log`](../logs/dual_rtl_test_usb.log) |
| monitor | 14/14 | [`logs/dual_rtl_test_monitor.log`](../logs/dual_rtl_test_monitor.log) |
| demo script | 1/1 | [`logs/dual_rtl_test_demo.log`](../logs/dual_rtl_test_demo.log) |
| new: two engines | 2/2 | [`logs/dual_rtl_test_dual.log`](../logs/dual_rtl_test_dual.log) |

The two new tests:

* `test_dual_uart_and_ws2812`: UART at 115,385 baud on engine 0 (P0) and an 8-LED WS2812 chain on engine 1 (P4) at the same time, each checked by the same independent far-end model the single-engine tests use. The host feeds both FIFOs over the one SPI port.
* `test_dual_pin_ownership`: engine 0 drives all pins low, engine 1 drives pins 0 to 3 high, and for owner masks 0x00, 0xFF and 0xA5 every pin's value and enable must come from its owner. It also loads engine 1 first and engine 0 second and reads engine 1's program back, so the memories are shown to be separate.

Negative controls, each a one-line RTL bug that the new tests have to catch, and do:

* engine 1's program memory written on every load, not only when selected: fails with `imem[0] = 0x8000, expected 0x8008` ([log](../logs/dual_negctl_imem_we.log)).
* engine 0's output enables not masked by the owner mask: fails with `mask 0xff: oe 0xff, expected 0x0f` ([log](../logs/dual_negctl_poe.log)).

Area after synthesis (LibreLane's Yosys step, same flow as the layout): 14,815 cells and 307,320 µm² of cell area, up from 8,692 cells and 176,825 µm² for the one-engine design ([dual](../logs/dual_synth_stat.rpt), [one engine](../logs/d412_synth_stat.rpt)). That is 74 % more cell area. The routed utilization will come from the layout run.

The watchdog and monitor-mode proofs (`formal/wdt.sby`, k-induction and BMC) pass on the dual-engine top level ([log](../logs/dual_formal_wdt.log)).

Layout (13 December, `/workspace/hardening/proj_dual2`): 35.7 % utilization, 22,926 cells, Magic and routing DRC 0, LVS clean, antenna 0, max slew and max cap 0, setup +8.36 ns and hold +0.250 ns in the worst corners ([metrics](../logs/dual2_8x4_metrics.json)). The first layout attempt had 18 slew and 4 cap violations on long nets, fixed with the repair settings in `src/config.json`. Tiny Tapeout precheck passed. Gate-level simulation of the placed-and-routed netlist (finished 14 December 04:36 CST): engine 22/23 with 1 skipped by design, USB 9/9, monitor 14/14, demo 1/1, protocols 23/23, two engines 2/2. Details in [`LOCAL_HARDENING.md`](LOCAL_HARDENING.md). This was the design of record from 14 to 17 December. On 17 December the 128-word memory + CRC-15 layout ([`IMEM_CRC.md`](IMEM_CRC.md), 67.8 % utilization) became the design of record; in it each engine has 128 words.

## Who did what

Harshitha chose to make the change ("do whichever will make us win", 13 December). The AI assistant (Grok Bot) designed the host interface and pin ownership, wrote the RTL change, the two tests and the negative controls, and ran the checks.
