# Jane Street protocol-emulator ASIC competition: submission pack (DRAFT, not submitted)

Status: **not submitted, repository private.** Jane Street has not published the final submission form yet (deadline 18 January 2027). Every external step below needs Harshitha's explicit OK. The earlier version of this page, with 6x4-era numbers, is kept in [`HISTORY.md`](HISTORY.md).

## The one idea

A protocol is a program, not a block of logic. ProtoEmu is a PIO-style bit-bang core with eight opcodes and a 64-word program memory. The hardware was frozen on 2 November 2026; WS2812, 1-Wire, PS/2, SWD, JTAG and CAN 2.0A were all added afterwards as firmware, each with a far-end model, an unbounded formal proof and a firmware mutation test. That is the judging question, "can the chip be reprogrammed to support protocols it wasn't designed for?", answered six times on frozen silicon. On 13 December a seventh followed, partly: the link pulses and auto-negotiation bursts of 10 Mbit Ethernet ([`ETHERNET.md`](ETHERNET.md); simulation only so far, and no frames, for reasons given there).

On 13 December a second, identical engine was added so two protocols can run at once ([`DUAL_ENGINE.md`](DUAL_ENGINE.md)). That is a hardware change; the frozen-since-2-November claim now applies to engine 0, which every earlier test still runs on.

The worked example a judge should read first: [`WALKTHROUGH_CAN.md`](WALKTHROUGH_CAN.md).

## Rules checklist

| the rules ask for | status | where |
|---|---|---|
| public repository | **not yet: private until Harshitha decides.** The FAQ allows developing privately and making it public at submission | - |
| RTL and tests | done | `src/`, `test/` |
| passing GDS and precheck from the Tiny Tapeout flow | done locally at 8x4 with the same LibreLane version (precheck: all 10 checks pass). The GitHub Action run is still to do: Actions are blocked by the account's spending limit | [`GDS_SIGNOFF.md`](GDS_SIGNOFF.md), [`LOCAL_HARDENING.md`](LOCAL_HARDENING.md) |
| architecture and instruction set | done | [`info.md`](info.md), README "The chip" |
| assembler or toolchain with example programs | done | `tools/peasm.py`, `firmware/*.pe` |
| verification write-up | done | README "How it's verified", [`VERIFICATION.md`](VERIFICATION.md), [`PROTOCOLS.md`](PROTOCOLS.md) |
| gate-level simulation (strongly recommended) | done | protocol suite 21/21 on the synthesized netlist ([log](../logs/test_protocols_gl_1201.log), 2026-12-01, with the CAN end-of-frame fix); post-PnR netlist: engine 22/23 + 1 skipped by design, USB 9/9, monitor 14/14, demo 1/1, protocols 11/11 (the 11 that existed then) |
| how AI tools were used | done | README "How this was built", statement below |
| video or demo (optional) | none | no chip or FPGA has run the design |

## What a judge can check in 10 minutes

You need cocotb 2, Icarus Verilog 12 or later and SymbiYosys (the OSS CAD Suite has all three).

| claim | command (from `test/` unless noted) | expected |
|---|---|---|
| engine tests | `python run_cocotb.py` | 23/23 pass |
| all protocol tests | `TESTMOD=test_protocols python run_cocotb.py` | 21/21 pass |
| CAN only | `COCOTB_TEST_FILTER=test_can TESTMOD=test_protocols python run_cocotb.py` | 6/6 pass |
| USB device | `TESTMOD=test_usb python run_cocotb.py` | 9/9 pass |
| monitor mode | `TESTMOD=test_monitor python run_cocotb.py` | 14/14 pass |
| a firmware proof | `cd formal && sby -f fw_can_tx.sby prove` | PASS |
| Ethernet link pulses and bursts | `COCOTB_TEST_FILTER=test_eth TESTMOD=test_protocols python run_cocotb.py` | 2/2 pass |
| everything above, one command | `tools/reproduce.sh` (repo root) | ALL PASS |
| assemble a protocol | `python3 tools/peasm.py firmware/swd.pe` (repo root) | 54 words |

## AI usage statement (draft for the form)

An AI assistant (Grok Bot) wrote most of the RTL, including the whole USB block, the firmware, the cocotb test benches and far-end models, the formal properties, the mutation tooling and the documentation, under Harshitha's direction. She chose the contest and the idea, set the rules the work ran under, and decided what came next. Because the same assistant wrote much of the design and many of the checks, acceptance rests on checks that don't depend on who wrote the code: far-end models written from datasheets, published known-answer vectors, unbounded formal proofs with negative controls, and mutation testing. [`AI_USB.md`](AI_USB.md) lists the bugs these caught, one of them in the AI's own checker. The line-by-line review of the USB RTL recorded there was done by the assistant; no human line-by-line review of it is recorded.

## Known limits (say these on the form too)

* Nothing has run on silicon or an FPGA. Everything is simulation, formal proof and the layout flow.
* USB at full speed through Tiny Tapeout's pads is electrically unproven; low speed is the safer claim.
* CAN ACK and error frames: added on 2026-12-13 with the CRC-15 unit of PR #67 (`firmware/can_node.pe`, simulation only, `test_can_node`: 10 good frames ACKed, 3 bad-CRC frames not ACKed and answered with an error flag). Limits: base frames, DLC 0..8, remote frames only with DLC 0, no error counters. The transmitter is unchanged: The host does stuffing and the CRC. Since 2026-12-01 the transmitter reads through end-of-frame bit 7 (one-instruction firmware fix), so the host sees a late error flag and retransmits; the chip does not retransmit by itself.
* PS/2 in both directions (64-word firmware) checks for host inhibit before each frame, not each bit (exact windows in [`ps2_inhibit_formal.md`](ps2_inhibit_formal.md)). With PR #67, `ps2_device_pb.pe` checks before every device-to-host bit and aborts the frame (simulation only; host-to-device transfers still are not abortable).
* Mutation survivors marked harmless are arguments; only the ones marked "proved" are proofs.
* Sign-off and test runs are local, not CI.

## Before submitting (each needs Harshitha's OK)

1. Done 13 December: the `top_module` rename to `tt_um_harshitha_venkatesh_2204_protoemu` ([PR #57](https://github.com/harshitha-venkatesh-2204/asic-competition/pull/57)). Still open: fill in `discord` in `info.yaml` (only Harshitha knows the handle).
1a. Done 13 December (Harshitha: "Do whichever will make us win"): a second engine, signed off locally on 14 December (35.7 % utilization, DRC/LVS/antenna/slew/cap 0, setup +8.36 ns, hold +0.250 ns, precheck passed, all gate-level suites pass; [`DUAL_ENGINE.md`](DUAL_ENGINE.md)). The 128-word memory and CRC-15 change (PR #67) is still being signed off.
2. Decide whether to read the USB RTL (`src/usb_dev.v`, `src/usb_phy.v`) herself before submitting, and update the AI statement if she does.
3. Make the repository public (the rules require a public link) from the Tiny Tapeout IHP template, so the GDS Action runs; check GDS, precheck and gl_test are green. This needs the Actions spending limit sorted out, or the custom-GDS route the FAQ allows for local hardening.
4. Optional: record a short demo (for example the CAN arbitration waveform, or the demo-board script in simulation). Not required.
4a. Say on the form that the design is timed for 48 MHz, that the demo board defaults to 60 MHz, and that USB needs exactly 48 MHz ([`CLOCK.md`](CLOCK.md)).
5. Fill in the final Jane Street submission form when it is published.
6. No payment is needed. Jane Street pays for the winners' tapeout.
