# Bigger program memory and a CRC-15 unit (13 December 2026, merged 17 December, PR #67)

Timeline, so nobody has to guess: engine 0's hardware was frozen on 2 November. The second engine was added on 13 December. On the evening of 13 December Harshitha asked for more of the spare area to be used ("Yes", 5:33 PM), and the AI assistant (Grok Bot) added the two blocks below. The change is [PR #67](https://github.com/harshitha-venkatesh-2204/asic-competition/pull/67). It passed layout sign-off, Tiny Tapeout precheck and all seven post-PnR gate-level suites (finished 16 December 22:48 CST), and was merged on 17 December. This layout is now the design of record.

## 128 words per engine

Each engine's program memory is now 128 x 16 bits, organised as two 64-word pages. Nothing about a 64-word program changes:

* A program runs in the page it starts in. The program counter wraps from word 63 back to word 0 inside that page, exactly as the 64-word core did (the engine's golden-model test checks this and failed until the wrap was kept).
* `jmp` still carries a 6-bit address, which means "this page".
* A new instruction, `far P`, makes the next `jmp` go to page P instead. That is the only way between pages.
* The host loads page 1 by sending `0x11 1` first. `0x80|a` and `0x40|a` then reach words 64 + a. `0x11` resets to 0, so an old host that never sends it gets the old 64-word map.

Two uses: a program longer than 64 words, or two separate programs kept loaded and switched between with one `far`.

## CRC-15 for CAN

A 15-bit CRC register with the CAN polynomial (x^15 + x^14 + x^10 + x^8 + x^7 + x^4 + x^3 + 1, 0x4599). While enabled it takes every bit the engine shifts with `in` or `out`, so the firmware gets the CRC of exactly what it sent or sampled, with no extra instructions per bit. In destuff mode it skips the bit that follows five equal bits, which is a CAN stuff bit, so it can be fed the wire as it is.

| instruction | does |
|---|---|
| `crc clr on` / `crc on destuff` / `crc off` | clear, enable, pick destuff mode |
| `crc hi` / `crc lo` | copy the CRC's top 7 bits / low 8 bits into ISR, to `push` to the host |
| `crc zero` | LB = 1 if the CRC is 0, which is what a correct frame leaves after its own CRC field; `jmp lb` acts on it |

All of these use encodings of the old MISC `nop` slot that no program used, so existing binaries decode the same.

## What is checked

`test/test_imem_crc.py`, 5/5 pass on the RTL ([`logs/imem_rtl_test_imem_crc_1214.log`](../logs/imem_rtl_test_imem_crc_1214.log), 2026-12-14) and 5/5 pass on the placed-and-routed netlist of proj_imem2 ([`logs/gl_8x4_imem2_summary.log`](../logs/gl_8x4_imem2_summary.log), finished 2026-12-16):

* CRC of ASCII "123456789" equals the published CRC-15/CAN check value, 0x059E.
* Random bit strings match the software reference `can_crc15()`.
* Whole CAN frames from `can_frame()`, CRC field included, leave 0 (`crc zero` sets FLAG); the same frame with one flipped bit doesn't.
* A negative control (polynomial 0x4599 changed to 0x4598) fails the check-value test ([log](../logs/imem_negctl_poly.log)).
* Destuff mode: the bit-stuffed frame as it is on the wire checks to 0; without destuff it doesn't.
* A program in words 64..127, reached with `far 1`, runs a loop there and comes back with `far 0`.

The other suites also pass on the placed-and-routed netlist: engine 22/23 (1 skipped by design), USB 9/9, monitor 14/14, demo 1/1, protocols 23/23, two engines 2/2 ([`LOCAL_HARDENING.md`](LOCAL_HARDENING.md)).

## CAN node that checks and ACKs (firmware/can_node.pe)

124 of the 128 words. TXD on P0, RXD on P1, clkdiv 11 at 48 MHz (32 ticks per bit at 125 kbit/s, sample at 75 %).

* The firmware destuffs on its own. Stuff bits are sampled with `tst`, so they reach neither the ISR nor the CRC. A stuff bit with the wrong level is a stuff error.
* It counts destuffed bits. After the 19 header bits it turns DLC into a bit count (8 * DLC + 15 to go) with three `in` instructions and `movx`. When the CRC field ends, `crc zero` decides.
* Good CRC: dominant ACK slot, status byte 0x00 to the host. Bad CRC: no ACK, status 0x01, and a 6-bit error flag starting right after the ACK delimiter. Stuff error: a 6-bit error flag from the next bit on.
* Every path from one sample to the next is 32 ticks. The pass ends are the tight ones (the header end uses all 32).
* Limits: base frames only (IDE 0); DLC 0..8; remote frames only with DLC 0; hard sync on SOF only (same as can_rx.pe); no error counters or fault confinement; no overload frames. It does not push the frame contents. Run can_rx.pe on engine 1 for those (not tested together yet).

Tests (`test/test_can_node.py`, 4/4 on the RTL and 4/4 at gate level on the placed-and-routed netlist, finished 2026-12-18, [GL log](../logs/gl_8x4_imem2_test_can_node_1218.log); the per-test logs below are the RTL runs; the CAN bus model from test_protocols.py, with the model node's own ACK turned off so only the chip can ACK):

* `test_can_node_acks_good_frames`: 5 frames, including 0x000 with 8 zero bytes and 0x7FF with 0xFF (heavy stuffing both ways) and an empty frame. All ACKed, status 0x00, nothing dominant after the ACK slot. Log: logs/can_node_acks_good_frames.log
* `test_can_node_random_frames`: 5 random frames (seed 1213, DLC 0..8). Log: logs/can_node_random_frames.log
* `test_can_node_bad_crc_no_ack`: 3 frames with one CRC bit flipped. Not ACKed, status 0x01, 6 dominant bits right after the ACK delimiter, and the next good frame is ACKed. Log: logs/can_node_bad_crc_no_ack.log
* Negative control: the firmware changed to ACK without looking at the CRC (`jmp lb ACK` to `jmp ACK`) must fail the bad-CRC test. Log: logs/can_node_negctl_always_ack.log
* `test_can_node_stuff_error_flag` (added 2026-12-14): a frame with its first stuff bit replaced (six dominant bits in a row). The chip drives TXD dominant once, starting 6.0 bits after SOF (the bit after the violation) for 6 bits, pushes no status byte, and ACKs a good frame afterwards. Log: logs/can_node_stuff_error_flag.log. Negative control: firmware that ignores a bad stuff bit after five dominant bits (`jmp lb Dst_ok` to `jmp Dst_ok`) fails it ("chip TXD dominant intervals: []"), log logs/can_node_negctl_ignore_stuff.log. Only the after-five-dominant case is tested; the after-five-recessive path is the mirror image and has no test of its own.
* Mutation run (simulation, tools/fw_mutants.py against the good-frame and bad-CRC tests, finished 2026-12-13 20:51 CST): **166 of 312 mutants killed, 146 survived**; 58 more were rejected by the assembler and are not counted. Of the survivors, 100 add one tick of delay, 20 remove one, and 26 are other kinds. With 32 ticks per bit and the sample at tick 24, many one-tick changes stay inside the bit, so the tests cannot see them; that is an argument, not a proof, and the survivors have not been triaged one by one. The stuff-error test was written after this run. Report: [fw_mutants_can_node.md](fw_mutants_can_node.md), log logs/fw_mutants_can_node_1213.log.

## PS/2 with a per-bit inhibit check (firmware/ps2_device_pb.pe, 2026-12-14)

78 words, so it needs this memory: the host-to-device part sits in words 64 and up. It is ps2_device_bidir.pe with one change in the device-to-host direction. Right after releasing CLK for clocks 2 to 11 the device reads CLK back. If the host is holding it low, the device lets go of DATA and CLK straight away, pulses the core flag (the status FLAG latches until the host clears it with control bit 2), and goes back to waiting for the bus. The byte is lost, so the host queues it again. The CLK phases are still exactly 40 us high and 40 us low.

Tests (`test/test_ps2_perbit.py`, 3/3 on the RTL and 3/3 at gate level on the placed-and-routed netlist, finished 2026-12-18, [GL log](../logs/gl_8x4_imem2_test_ps2_perbit_1218.log); the per-test logs below are the RTL runs; the PS/2 host models from test_protocols.py):

* `test_ps2_pb_scancodes`: six bytes with no inhibit. Framing, parity, DATA timing correct; every CLK phase 40 us. Log: logs/ps2_pb_scancodes.log
* `test_ps2_pb_inhibit_mid_frame`: the host pulls CLK low after four clocks. 100 us later and for the next 200 us the device drives neither line; FLAG is set. The host releases, clears FLAG and queues the byte again; it arrives intact and FLAG stays clear. Log: logs/ps2_pb_inhibit_mid_frame.log
* `test_ps2_pb_command_then_reply`: host-to-device commands 0xFF, 0xED, 0x02 (data and parity/stop status reach the MCU) with device replies 0xFA/0xAA, so the moved host-to-device code still works. Log: logs/ps2_pb_command_then_reply.log
* Negative control: the old ps2_device_bidir.pe in the mid-frame inhibit test fails ("device still drives CLK during inhibit"). Log: logs/ps2_pb_negctl_old_fw.log

Not covered: only one inhibit point (after the fourth clock) is simulated; there is no formal proof for this firmware (the windows in ps2_inhibit_formal.md are for ps2_device_bidir.pe); an inhibit during a host-to-device transfer still isn't handled; no mutation run yet.

## Sign-off

* Layout: clean on the second try (proj_imem2: DRC, LVS, antenna, slew and cap all 0; setup +4.85 ns, hold +0.247 ns; 67.8 % utilization, 45,108 cells) and the TT precheck passed.
* Post-PnR gate-level simulation finished 16 December 22:48 CST, all seven suites pass: engine 22/23 (1 skipped by design), USB 9/9, monitor 14/14, demo 1/1, protocols 23/23, two engines 2/2, memory + CRC-15 5/5 ([summary](../logs/gl_8x4_imem2_summary.log)).
* Gate level, 2026-12-18: `test_can_node` 4/4 and `test_ps2_perbit` 3/3 on the committed placed-and-routed netlist ([summary](../logs/gl_8x4_imem2_can_ps2_summary.log)). The negative controls were run on the RTL only.
* Not done: a formal proof for `can_node.pe` or `ps2_device_pb.pe`, a mutation run for `ps2_device_pb.pe`, and running `can_node.pe` and `can_rx.pe` together on the two engines. Details in [`LOCAL_HARDENING.md`](LOCAL_HARDENING.md).

## Update, 2026-12-13 evening

* The assembler now refuses a jmp whose label is on another 64-word page unless a far to that page comes right before it (tools/peasm.py). All 27 firmware files still assemble.
* test_imem_128_far_jump had a bug: the label it jumped back to was never defined, and it counted pin edges only after the run command returned, when the program had already finished. Fixed. It passes in simulation: logs/imem_far_jump.log.
* Negative control: with far ignored in the RTL (jtarget always stays on the current page), the same test fails, as it should: logs/imem_negctl_far.log.
* The RTL itself has not changed since the commit that is being hardened. Only the test and the assembler changed.
