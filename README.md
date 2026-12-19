# ProtoEmu

ProtoEmu is a small programmable I/O core that picks up protocols it wasn't designed for when you load new firmware. The chip has two identical engines, 128 words of program memory each, and a CRC-15 unit. Local sign-off uses 67.8% of an 8x4 tile.

The first engine's hardware froze on 2 November 2026. Since then that engine has taken on WS2812 LED strips, 1-Wire sensors, PS/2 keyboards, ARM Serial Wire Debug (SWD), JTAG, and CAN 2.0A. Each of those is a new program, with a far-end model, an unbounded formal proof, and a firmware mutation test.

On 13 December 2026 the silicon changed, to use area the first layout had left empty: a second engine so two protocols can run at once, program memory from 64 to 128 words per engine, and a CRC-15 unit so firmware can check a CAN frame, ACK it, and flag an error ([`docs/DUAL_ENGINE.md`](docs/DUAL_ENGINE.md), [`docs/IMEM_CRC.md`](docs/IMEM_CRC.md)). The same day, firmware for the link pulses and auto-negotiation bursts of 10 Mbit Ethernet was added. Mutation testing killed 79 of 125 ([`docs/ETHERNET.md`](docs/ETHERNET.md): 75/125 on the first run, then 4/50 when those survivors were re-run on the current test). The two Ethernet tests passed post-PnR gate-level simulation as tests 22–23 of the protocol suite (23/23, [summary](logs/gl_8x4_imem2_summary.log)). There is no formal proof yet, and a full frame does not fit ([why](docs/ETHERNET.md#why-a-full-10base-t-frame-doesnt-fit)). The CAN node has a simulation test and a mutation score, and no formal proof yet.

It's my entry to the [Jane Street protocol-emulator ASIC competition](https://blog.janestreet.com/protocol-emulator-asic-competition/) (deadline 18 January 2027): a Tiny Tapeout chip, IHP 130 nm, 8x4 tiles, 48 MHz, Apache-2.0.

![CAN arbitration on ProtoEmu: the chip sends ID 0x123, another node sends 0x122, and the chip backs off on the last ID bit](docs/img/can_arbitration_loss.png)

*CAN, a protocol the core was never designed for, running as firmware: the chip loses arbitration on the last ID bit, stops driving, and reads back the winner's frame. Drawn from the simulation's waveform file.*

**Start here.** [`docs/WALKTHROUGH_CAN.md`](docs/WALKTHROUGH_CAN.md) follows CAN from firmware to a bus model, proofs, mutation testing, and a wrong-clock test. It opens with a one-minute summary. The full page takes about ten minutes.

**A note on AI.** I set the goal, the rules, and the direction. An AI assistant (Grok Bot) wrote most of the RTL, firmware, tests, proofs, and docs. The evidence is checks that don't depend on who wrote the code. Details: [how this was built](#how-this-was-built-what-the-ai-did-and-what-i-did).

## What the contest asks for, and where it is

| the rules ask for | here |
|---|---|
| RTL and tests | [`src/`](src), [`test/`](test) (cocotb on Icarus, RTL and gate level) |
| passing GDS and precheck from the Tiny Tapeout flow | run locally with the same LibreLane version: [8x4 sign-off](#8x4-sign-off), [`docs/LOCAL_HARDENING.md`](docs/LOCAL_HARDENING.md). The GitHub Action run is still to do (see the [submission pack](docs/JANE_STREET_SUBMISSION.md)) |
| architecture and instruction set | [`docs/info.md`](docs/info.md) (the Tiny Tapeout datasheet page), [the chip](#the-chip) below |
| assembler or toolchain with example programs | [`tools/peasm.py`](tools/peasm.py), one program per protocol in [`firmware/`](firmware) |
| write-up of the verification approach | [how it's verified](#how-its-verified), [`docs/VERIFICATION.md`](docs/VERIFICATION.md), [`docs/PROTOCOLS.md`](docs/PROTOCOLS.md) |
| gate-level simulation (strongly recommended) | [placed-and-routed netlist at gate level](logs/gl_8x4_imem2_summary.log): protocols 23/23 and every other suite pass (2026-12-16) |
| how AI tools were used | [how this was built](#how-this-was-built-what-the-ai-did-and-what-i-did) |
| video or demo (optional) | none yet: no chip or FPGA has run this |

## The chip

The chip has two copies of the same engine, and a host-set mask gives each pin to one of them. Each engine is a bit-banging processor in the style of the RP2040's PIO (programmable I/O): eight opcodes, a 128-word program memory in two 64-word pages, eight pins, and a 4-deep FIFO in each direction. Every instruction carries a 0 to 15 tick delay, and a 16-bit divider sets how long a tick is. That's all the timing there is, and it's enough to land a UART bit, a 1.25 µs WS2812 pulse, or an 8 µs CAN bit on its slot.

Two other blocks share the die. One is a hardware USB 1.1 device (low or full speed, endpoint 0 only). The other is a monitor mode, where the same core watches a live bus and records the first rule it breaks. The USB block is the most AI-written part of the chip. [How this was built](#how-this-was-built-what-the-ai-did-and-what-i-did) says how it was checked.

```mermaid
flowchart LR
  host["Host MCU (RP2040)\nSPI master"] -- "ui[0..2]" --> spi["Host SPI slave\n+ command decoder"]
  spi -- "uo[0] MISO" --> host
  spi --> imem["Program memory\n128 x 16 bit"]
  spi <--> fifo["TX / RX FIFOs\n4 deep each"]
  imem --> core["Engine core\nX, Y, OSR, ISR, LB, FLAG\nclock divider"]
  fifo <--> core
  core <--> mux{"uio pin mux"}
  usb["USB 1.1 device"] <--> mux
  mux <--> pins["uio[0..7]"]
```

Pinout and the SPI command list are in [`docs/info.md`](docs/info.md).

## How you reprogram it

A host microcontroller (the RP2040 on the Tiny Tapeout demo board) talks to the chip over a 3-wire SPI port. Writing `0x80|a` followed by two bytes loads program word *a*. `0x01` sets the clock divider, `0x02` runs or resets the core, and `0x03` and `0x04` push and pop the FIFOs. A protocol is one small text file. [`tools/peasm.py`](tools/peasm.py) turns it into those words.

This is the whole WS2812 driver, 12 words ([`firmware/ws2812.pe`](firmware/ws2812.pe), comments trimmed):

```
.pin DIN 0
        set pin DIN 0
        set oe DIN 1
top:    pull                  # next byte from the host; stalls low = LED latch
        set x 6
bit:    set pin DIN 1 [2]     # 3 ticks high
        out DIN msb [2]       # 3 ticks of data bit
        set pin DIN 0 [1]     # 2 ticks low
        jmp x-- bit [1]       # 2 ticks low, 10 ticks per bit
        set pin DIN 1 [2]     # bit 7 unrolled, so byte boundaries keep 10 ticks
        out DIN msb [2]
        set pin DIN 0
        jmp top
```

At 48 MHz with a divider of 5, a tick is 125 ns and a bit is 1.25 µs. The measured pulses are 375 ns and 750 ns high for a 0 and a 1. The simulation checks every pulse in a frame against the datasheet window.

## Protocols

The first two rows and USB are the original design. Everything below them was added as firmware after the first engine froze. The CAN node row needs the CRC-15 unit and the 128-word memory. Timing, what the host does, and the exact tests are in [`docs/PROTOCOLS.md`](docs/PROTOCOLS.md).

| protocol | words | far-end model in simulation | formal proof (unbounded) | firmware mutants killed |
|---|---|---|---|---|
| UART TX/RX (8N1, 8E1, echo), SPI master modes 0 to 3, I2C master with clock stretching and arbitration | `firmware/uart_*.pe`, `spi_*.pe`, `i2c_*.pe` | matching decoders, slaves and an I2C slave | `formal/fw_uart.sby`, `fw_spi.sby`, `fw_i2c.sby` | see the certificate below |
| Bus monitors for UART, I2C, SPI | `firmware/chk_*.pe` | protocol models plus fault injection | monitor never drives a pin | see the certificate below |
| [WS2812](docs/PROTOCOLS.md#ws2812--neopixel-led-chains-firmwarews2812pe-12-words) | 12 | 8-LED chain, datasheet window on every pulse | [`fw_ws2812.sby`](formal/fw_ws2812.sby) | [42/44](docs/fw_mutants_ws2812.md) |
| [1-Wire master](docs/PROTOCOLS.md#1-wire-master-firmwareonewirepe-28-words) | 28 | DS18B20-style slave with ROM and CRC-8 | [`fw_onewire.sby`](formal/fw_onewire.sby) | [76/84](docs/fw_mutants_onewire.md) |
| [PS/2 device to host](docs/PROTOCOLS.md#ps2-device--host-firmwareps2_devicepe-35-words) | 35 | PS/2 host: framing, parity, timing, inhibit | [`fw_ps2.sby`](formal/fw_ps2.sby) | [106/117](docs/fw_mutants_ps2_device.md) |
| [PS/2 both directions](docs/PROTOCOLS.md#ps2-device-both-directions-firmwareps2_device_bidirpe-59-words) | 59 | PS/2 host that sends commands and checks ACK | [`fw_ps2_device_bidir.sby`](formal/fw_ps2_device_bidir.sby), [inhibit windows](docs/ps2_inhibit_formal.md) | [173/197](docs/fw_mutants_ps2_bidir.md) |
| [ARM SWD probe](docs/PROTOCOLS.md#arm-swd-probe-firmwareswdpe-54-words) | 54 | ADIv5 debug port with memory access, WAIT and FAULT | [`fw_swd.sby`](formal/fw_swd.sby) | [129/173](docs/fw_mutants_swd.md) |
| [JTAG probe](docs/PROTOCOLS.md#jtag-probe-firmwarejtagpe-12-words) | 12 | IEEE 1149.1 TAP, all 16 states | [`fw_jtag.sby`](formal/fw_jtag.sby) | [32/38](docs/fw_mutants_jtag.md) |
| [10BASE-T link pulses and auto-negotiation bursts](docs/ETHERNET.md). Stretch goal, partly done: no frames ([why](docs/ETHERNET.md#why-a-full-10base-t-frame-doesnt-fit)) | 37 | 802.3 pulse-timing model: 16 ms link pulses, 17-pulse bursts decoded back to the code word | not yet ([negative control](logs/test_eth_negctl_1213.log)) | [79/125](docs/ETHERNET.md) |
| [CAN node that checks CRC-15, ACKs and flags errors](docs/IMEM_CRC.md#can-node-that-checks-and-acks-firmwarecan_nodepe). Needs the CRC-15 unit and 128-word memory | 124 | CAN bus model, simulation on the RTL and on the placed-and-routed netlist (4/4): 10 good frames ACKed, 3 bad-CRC frames not ACKed and answered with an error flag, stuff error flagged | not yet | [166/312](docs/fw_mutants_can_node.md) |
| [CAN 2.0A](docs/WALKTHROUGH_CAN.md): transmitter with arbitration, listen-only receiver | 56 and 16 | two-node wired-AND bus, ACKs only good CRCs | [`fw_can_tx.sby`](formal/fw_can_tx.sby), [`fw_can_rx.sby`](formal/fw_can_rx.sby) | **[156/177](docs/fw_mutants_can_tx_1207.md)** killed. 21 survivors, each with a reason checked by simulation or the proof ([summary](docs/WALKTHROUGH_CAN.md#5-mutation-testing)). Receiver [45/52](docs/fw_mutants_can_rx.md) |
| USB 1.1 device (fixed hardware) | `src/usb_*.v` | host model plus chapter 9 requests | [`usb_dev.sby`](formal/usb_dev.sby), loopback for 0 to 2 byte packets | [488/509](docs/usb_mutants_auto.md) RTL mutants |

The mutation scores are the recorded runs. SWD and PS/2 device-to-host each gain one kill after a test-bench fix: 130/173 and 107/117. The CAN and PS/2 two-way scores include a re-run that added the cases the first run showed were missing. Ethernet is 79/125 (75/125, then 4/50). Its 46 survivors are not triaged, and [`docs/ETHERNET.md`](docs/ETHERNET.md) treats them as open gaps. For the other firmware, every survivor is listed with the reason it is judged harmless. Those reasons are arguments. The docs say which survivors are proved.

Every proof has at least one negative control: a one-instruction firmware bug that the same proof has to reject, and it does.

## How it's verified

**Simulation.** The tests are cocotb 2 on Icarus Verilog, run on the RTL and again on the gate-level netlist that Yosys maps to IHP sg13g2 cells. The engine suite has 23 tests, USB 9, the monitor 14, the demo script 1, and the protocol suite 23 (21 on 1 December 2026, plus two Ethernet tests). After the CAN end-of-frame fix, those 21 passed 21/21 on RTL ([log](logs/test_protocols_rtl_1201.log)) and on the synthesized gate-level netlist ([log](logs/test_protocols_gl_1201.log)), both on 2026-12-01. The current placed-and-routed netlist passes 23/23 ([summary](logs/gl_8x4_imem2_summary.log)). One engine test is skipped at gate level on purpose, because it reads internal state that the netlist doesn't expose. Line and toggle coverage of the RTL is 100% ([`docs/coverage/summary.md`](docs/coverage/summary.md)).

**Formal.** Where a firmware has a proof, SymbiYosys runs it on the real `pe_core.v`, with any host data, any FIFO timing, and any far-end behaviour. The proofs use k-induction, so a pass holds for all time, not only for a fixed number of cycles. The core, the FIFOs, the USB state machine, and the watchdog have their own proofs. Where a claim could pass without the interesting case ever happening, a cover run shows that case is reachable.

**Mutation testing.** For each firmware, a script makes small changes one at a time (a delay off by one, a flipped bit order, a deleted instruction) and checks that the tests, or a proof, notice. A mutant that nothing notices is either a gap in the checking or a change that doesn't matter, and each survivor is triaged. For the original UART, SPI, I2C, and monitor firmware the bar is higher: each mutant has to be caught by a proved property, or proved equivalent to the original program. The first set of 137 mutants ended at 135 killed plus 2 proved equivalent. A second set of 222 mutants from nine operators that nobody tuned the checks against ended at 212 killed plus 10 proved equivalent ([`docs/DEEP_CERT.md`](docs/DEEP_CERT.md), [`docs/COMBINED_CERT.md`](docs/COMBINED_CERT.md)).

## 8x4 sign-off

This is the current design: two engines, 128 words of program memory per engine, and a CRC-15 unit, on 8x4 tiles ([`docs/DUAL_ENGINE.md`](docs/DUAL_ENGINE.md), [`docs/IMEM_CRC.md`](docs/IMEM_CRC.md)).

| check | result |
|---|---|
| LibreLane flow (IHP sg13cmos5l) | finished, exit 0 |
| design-rule violations (Magic DRC, routing DRC), antenna violations | 0, 0, 0 |
| LVS (layout matches the netlist) | clean |
| max slew / max capacitance violations | 0 / 0 |
| setup slack, worst corner, 20.8 ns clock | +4.85 ns |
| hold slack, worst corner | +0.247 ns |
| utilization | 67.8% of 1,208,170 µm² (45,108 cells) |
| Tiny Tapeout precheck (KLayout DRC and 9 other checks) | all 10 pass |
| gate-level simulation of the placed-and-routed netlist | engine 22 of 23 (1 skipped by design), USB 9/9, monitor 14/14, demo 1/1, protocols 23/23 (Ethernet included), two engines 2/2, 128-word memory and CRC-15 5/5, CAN node 4/4, PS/2 per-bit inhibit 3/3 |

These numbers are for top module `tt_um_harshitha_venkatesh_2204_protoemu`. Hardened 14 December, precheck the same day, gate-level runs finished 16 December 22:48 CST ([summary](logs/gl_8x4_imem2_summary.log)). The CAN node and PS/2 per-bit tests were run afterwards on the same netlist and finished 18 December 23:54 CST: CAN node 4/4, PS/2 per-bit inhibit 3/3 ([summary](logs/gl_8x4_imem2_can_ps2_summary.log)). The two-engine layout signed off before this one (35.7 % utilization, setup +8.36 ns, hold +0.250 ns), and the one-engine layout before that (20.5 %), are in [`docs/LOCAL_HARDENING.md`](docs/LOCAL_HARDENING.md).

This sign-off was run locally, with the same LibreLane version as the Tiny Tapeout GitHub action, because the action wasn't available. Tables and commands: [`docs/LOCAL_HARDENING.md`](docs/LOCAL_HARDENING.md) and [`docs/GDS_SIGNOFF.md`](docs/GDS_SIGNOFF.md). A rebuild of the 6x4 version matches the last green CI run on every number I compared.

## Known limits

* CAN TXD: the transmitter drives it push-pull, so the frame needs no pull-up. A pull-up on TXD (10 kΩ to 3.3 V, or the transceiver's internal one) is assumed while the pin is undriven: power-up, reset, and monitor mode. No board has been built. Two open-drain mutants of `can_tx.pe` count as harmless only if that pull-up exists ([`docs/can_tx_startup_equiv_1210.md`](docs/can_tx_startup_equiv_1210.md)).
* The design is timed for 48 MHz. The demo board defaults to 60 MHz. Firmware protocols only need a different divider ([`docs/CLOCK.md`](docs/CLOCK.md), computed, not simulated at 60 MHz). USB needs exactly 48 MHz.
* No chip or FPGA has run any of this. Everything is simulation, formal proof, and the layout flow.
* USB at full speed through Tiny Tapeout's pads is electrically unproven. Low speed is the safer claim. The loopback proof covers packets of 0 to 2 bytes.
* CAN node: with the CRC-15 unit and 128-word memory (merged 17 December, PR #67), `can_node.pe` checks the CRC of other nodes' frames, ACKs good ones, and sends an error flag on a CRC or stuff error. That is simulation (`test_can_node`), not a formal proof ([docs/IMEM_CRC.md](docs/IMEM_CRC.md)). Limits: base frames only, DLC 0..8, remote frames only with DLC 0, hard sync on SOF only, no error counters or fault confinement. Frame contents come from `can_rx.pe` on the second engine, not from the node itself. No hardware test. The transmitter still needs the host to stuff the bits and add the CRC. It reads the bus back through end-of-frame bit 7, so the host sees a late error and can retransmit. The chip does not retransmit by itself. Details are in the [walk-through](docs/WALKTHROUGH_CAN.md).
* PS/2 in both directions (`ps2_device_bidir.pe`, 64-word core) checks whether the host is inhibiting the clock before each frame, not before each bit. With the 128-word memory (PR #67), `ps2_device_pb.pe` also checks before each bit of a device-to-host frame and aborts (simulation, [`docs/IMEM_CRC.md`](docs/IMEM_CRC.md)). On the 64-word firmware, a host that starts inhibiting 1 to 3 ticks (10 to 30 µs) before a device-to-host frame, or 1 to 5 ticks before a host-to-device frame, is missed and that byte is lost. Older inhibits are proved to be honoured. The exact windows are in [`docs/ps2_inhibit_formal.md`](docs/ps2_inhibit_formal.md).
* SWD retries on WAIT and aborts on FAULT in host software, as CMSIS-DAP does.
* The mutation survivors listed as harmless are arguments. Only the ones marked "proved" are proofs.

## How this was built: what the AI did and what I did

The goal and the decisions are mine. Most of the typing wasn't.

I chose the contest and the idea: one engine that takes on protocols it wasn't designed for. I set the rules the work runs under. The repository stays private until I say otherwise. Nothing is submitted, spent, or sent without my approval. Results are reported as measured. I made the calls that changed direction. In November I moved the effort away from hunting for checks only an AI could write, and onto new firmware protocols, the 8x4 tile size, and this write-up. The standard I set for the write-up is a complete working design, documentation a judge can follow, and one clear idea told well.

An AI assistant, Grok Bot, did most of the building under that direction. It wrote the RTL, including the USB block, the firmware, the cocotb test benches and far-end models, the formal properties, the mutation tooling, and the documentation. It ran the daily loop of simulating, proving, mutating, and hardening, and it reported what passed and what failed. I decided what came next.

The same assistant wrote much of the design and many of the checks, so its say-so is not the evidence. The checks that count don't depend on who wrote the code: far-end models written from datasheets, known-answer vectors from published captures, formal proofs, and mutation testing. They found real mistakes in the AI's own work. A USB receiver re-synchronised twice on a skewed edge. A watchdog could miss a fire. A CRC5 bit-order error sat in the AI's own checker ([`docs/AI_USB.md`](docs/AI_USB.md)). The USB block is the most AI-written part of the chip. The line-by-line review recorded there was done by the assistant. No human line-by-line review of the USB RTL is recorded.

I also tested whether AI-written checks could find bugs that rule-based ones can't. A local 7B open-weights model (Qwen2.5-Coder-7B) proposed properties about each firmware, and the formal tool kept only the ones it could prove. It rejected every false proposal. The properties that survived did catch planted bugs. `tools/isa_mine.py`, which derives per-instruction facts by fixed rules with no AI at all, caught every one of those bugs too. Counting a kill for the AI only when no rule-based fact also makes it, the strict AI-unique count is zero ([`docs/COMBINED_CERT.md`](docs/COMBINED_CERT.md)). An earlier count showed 16 AI-unique kills, but each of them turned out to be caught by a rule-based fact once those were added to the control.

I don't claim the AI finds things the rules miss. The fair reading is that AI-written checks independently agree with the rule-based verification. The proof decides whether firmware is correct, whoever suggested the property.

## Reproduce

You need cocotb 2, Icarus Verilog 12 or later, and SymbiYosys (the OSS CAD Suite has all three). One command runs the main checks: `tools/reproduce.sh` (`QUICK=1 tools/reproduce.sh` for the protocol suite only). Or one at a time:

```
cd test && python run_cocotb.py                       # engine tests
TESTMOD=test_protocols python run_cocotb.py           # all protocol tests
COCOTB_TEST_FILTER=test_can TESTMOD=test_protocols python run_cocotb.py   # CAN only
TESTMOD=test_usb python run_cocotb.py                 # USB
cd ../formal && sby -f fw_can_tx.sby prove            # one protocol proof
python3 ../tools/peasm.py ../firmware/swd.pe          # assemble a firmware
```

The mutation commands are in [`docs/PROTOCOLS.md`](docs/PROTOCOLS.md) and the layout commands in [`docs/LOCAL_HARDENING.md`](docs/LOCAL_HARDENING.md). The demo-board script is `demo/tt_demo.py`. It runs unmodified in simulation, but it hasn't run on a board because no chip exists yet.

## Where things are

`src/` RTL. `firmware/` the protocol programs. `test/` cocotb tests and far-end models. `formal/` SymbiYosys proofs. `tools/` assembler, mutation and certificate scripts. `docs/` the evidence. [`docs/HISTORY.md`](docs/HISTORY.md) keeps the older README sections, including the local-LLM experiments. [`PLAN.md`](PLAN.md) is the working log.
