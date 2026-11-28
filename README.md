# ProtoEmu: one small programmable I/O core, many protocols, each one proven

**Tiny Tapeout · IHP 130 nm · 8x4 tiles · 48 MHz · Apache-2.0** ·
entry for the [Jane Street protocol-emulator ASIC competition](https://blog.janestreet.com/protocol-emulator-asic-competition/)
(deadline 18 Jan 2027).

**The one idea.** ProtoEmu is a tiny programmable I/O core (8 opcodes, 64 instructions, 8 pins, 4-deep FIFOs).
Protocols are *programs*, not hardware. The RTL was frozen on 2026-11-02. Since then it has been reprogrammed for
**WS2812, 1-Wire, PS/2 (both directions), ARM SWD, JTAG and CAN** (transmitter with arbitration + listen-only receiver), none of which it was designed for, with no change to the silicon.
Every protocol carries the same evidence: an independent far-end model written from the datasheet, RTL **and**
gate-level simulation, firmware mutation testing, and an unbounded formal proof on the real core. AI proposes
properties; the formal tool decides.

## What is on the die
1. **The engine** (`src/pe_core.v`): a PIO-style bit-banging CPU. Its instructions are SET/OUT/IN a pin, WAIT for a
   pin, JMP on X/Y/last bit/FIFO state, PULL/PUSH, and a 0–15 tick delay on every instruction, plus a 16-bit clock divider.
2. **A hardware USB 1.1 device** (LS/FS, endpoint-0 enumeration), written with an AI agent and checked independently
   ([`docs/AI_USB.md`](docs/AI_USB.md)).
3. **A bus monitor / fault injector** mode: the same engine checks a live bus (CHK instructions) or corrupts its own
   output with a seeded fault model ([`docs/MONITOR_FUZZ_PCF.md`](docs/MONITOR_FUZZ_PCF.md)).

## How you reprogram it
A host MCU (the TT demo board's RP2040) talks to the chip over a 3-wire SPI port:
`0x80|a` writes program word *a*, `0x01` sets the clock divider, `0x02` runs/resets, `0x03`/`0x04` push/pop the FIFOs.
A whole protocol is one small text file, assembled by `tools/peasm.py`. For example, this is the complete
WS2812 LED driver (12 words, cycle-exact 1.25 µs bits):
```
.pin DIN 0
        set pin DIN 0
        set oe DIN 1
top:    pull                  # next byte from the host (stalls low = LED latch)
        set x 6
bit:    set pin DIN 1 [2]     # 3 ticks high
        out DIN msb [2]       # 3 ticks of the data bit
        set pin DIN 0 [1]     # 2 ticks low
        jmp x-- bit [1]       # 2 ticks low: 10-tick bit
        set pin DIN 1 [2]     # bit 7, unrolled so the byte boundary keeps 10 ticks
        out DIN msb [2]
        set pin DIN 0
        jmp top
```
(full file with comments: [`firmware/ws2812.pe`](firmware/ws2812.pe)).

## Protocols, with evidence
Details, timing and reproduction commands for every row: [`docs/PROTOCOLS.md`](docs/PROTOCOLS.md).

| protocol | firmware | far-end model in sim | RTL / gate level | formal (unbounded) | firmware mutants killed |
|---|---|---|---|---|---|
| UART TX/RX 8N1, 8E1, echo | `uart_*.pe` | UART decoder/driver | PASS / PASS | 8E1 frame | program-mutation certificate (below) |
| SPI master, modes 0–3 | `spi_*.pe` | SPI slave | PASS / PASS | modes 0–3 | certificate (below) |
| I2C master (write, repeated-start read, clock stretching, arbitration) | `i2c_*.pe` | I2C slave | PASS / PASS | yes | certificate (below) |
| Bus monitors (UART, I2C, SPI 0–3 checkers) | `chk_*.pe` | protocol + fault injection | PASS / PASS | monitor never drives | certificate (below) |
| **WS2812 / NeoPixel** *(added after freeze)* | `ws2812.pe` (12 words) | 8-LED chain, datasheet window on every pulse | PASS / PASS | bit timing W1–W4 | 42/44 (2 argued equivalent) |
| **1-Wire master** *(added after freeze)* | `onewire.pe` (28 words) | DS18B20-style slave, ROM + scratchpad, CRC-8 | PASS / PASS | pulse widths + recovery O1–O5 | 76/84 (8 idle-latency, argued equivalent) |
| **PS/2 device → host** *(added after freeze)* | `ps2_device.pe` (35 words) | PS/2 host: framing, odd parity, timing, inhibit | PASS / PASS | frame + parity + CLK P1–P4 | 107/117 (10 argued equivalent: idle time, start-up writes) |
| **PS/2 device, both directions** *(added after freeze)* | `ps2_device_bidir.pe` (59 words) | PS/2 host sender: inhibit, request-to-send, ACK; bad parity and bad stop bit reported | PASS / PASS | both directions B1–B5 (frame, CLK phases, ACK); host-inhibit window bounds I2–I4, gap kept as a counterexample | 173/197 (22 argued equivalent; the 2 real-gap survivors are killed by the inhibit proof) |
| **ARM SWD probe** *(added after freeze)* | `swd.pe` (54 words) | ADIv5 SW-DP + MEM-AP target: line reset, JTAG-to-SWD, DPIDR, posted AP reads, WAIT/FAULT/sticky errors, parity | PASS / PASS | turnaround + SWCLK timing S1–S4 | 130/173 (43 only stretch or trim SWCLK high, argued equivalent) |
| **JTAG probe** *(added after freeze)* | `jtag.pe` (12 words) | IEEE 1149.1 TAP: all 16 states, IDCODE, BYPASS, 32-bit USER register | PASS / PASS | TMS/TDI setup + TCK timing J1–J3 | 32/38 (6 only stretch TCK low between bytes or at start-up, argued equivalent) |
| **CAN 2.0A transmitter + listen-only receiver** *(added after freeze)* | `can_tx.pe` (59 words), `can_rx.pe` (16 words) | two-node wired-AND bus + ISO 11898 node: destuff, CRC-15, ACK only good frames, arbitrates with its own frame | PASS / PASS | TX: bit grid + arbitration K1–K4 (TXD recessive after a lost bit, any bus); RX: R1–R4 (never drives a pin, samples at 75 % on a 16-tick grid, end of frame only after 7 recessive bits, 8-bit bytes) | 136/186 TX + 45/52 RX (the 3 RX sample-point survivors are killed by a clock-mismatch simulation; 57 others argued equivalent: end-of-frame threshold, padding, start-up, TX sample point ±1 tick; 1 more killed by the proof) |
| USB 1.1 device LS/FS | fixed RTL (`usb_*.v`) | host model + chapter 9 | PASS / PASS | FSM invariants D1–D15; loopback 0–2 bytes | 488/509 RTL mutants |

Every formal row has a **negative control**: a one-instruction firmware bug that the same proof must reject, and does.

What a CAN arbitration loss looks like on the chip's pins (drawn from the RTL simulation's VCD, not by hand):
[`docs/img/can_arbitration_loss.png`](docs/img/can_arbitration_loss.png), explained in the CAN section of [`docs/PROTOCOLS.md`](docs/PROTOCOLS.md).

**CAN in one paragraph.** The same small programmable I/O core also runs a CAN 2.0A transmitter with arbitration-loss detection and a listen-only receiver, a protocol it was not designed for, with no silicon change. Evidence: the waveform [`docs/img/can_arbitration_loss.png`](docs/img/can_arbitration_loss.png) (drawn from the RTL simulation's VCD); unbounded proofs for the transmitter (K1-K4, `formal/fw_can_tx.sby`: one bit grid, TXD recessive after a lost bit and after the ACK slot) and the receiver (R1-R4, `formal/fw_can_rx.sby`: listen-only, 75 % sample point on a 16-tick grid, end of frame after 7 recessive bits, 8-bit bytes), both with negative controls; and `test_can_rx_clock_mismatch`, which checks the 75 % sample point in simulation against a far node whose clock is -0.4 % / +1.7 % off and whose rising edges are up to 25 % of a bit late (it kills the 3 one-tick sample-point mutants the earlier tests missed). Limits, stated plainly: the chip cannot ACK or send error frames (that needs on-chip CRC-15, an RTL change); bit stuffing and CRC-15 are done by the host; hard sync on SOF only, so tolerance is a fraction of a percent; no hardware test; checks were run locally, not in CI.

## How it is verified
* **Simulation.** cocotb 2 + Icarus on the RTL and on the IHP sg13g2 gate-level netlist. Engine 23/23, USB 9/9,
  monitor 14/14, demo 1/1, protocols 15/15, on RTL and gate level (full suites, `logs/suites_1121_2125.log`; the 4 PS/2
  both-directions tests were added later and pass RTL + GL in `logs/suites_1123_proto.log`; the protocol suite with the 4 CAN tests
  is 19/19 on RTL (`logs/test_protocols_rtl_1127.log`; gate level 18/18 before the 4th CAN test was added, `logs/suites_1126_proto.log`; the 19-test GL run is recorded in PLAN.md); at gate level the fuzzer-vs-golden-model random test is skipped by design (`skip=GL`) because it reads internal core state). Line/toggle coverage 100 %/100 %.
* **Formal.** SymbiYosys k-induction / PDR: core, FIFO, fuzzer-off equivalence, USB FSM, watchdog, and one proof per
  protocol firmware running on the real `pe_core.v` with any host data and any far-end behaviour.
* **Program-mutation certificate.** Every firmware is mutated and each mutant must be caught by a *proved* property.
  Set v1: **135/137 killed; both survivors proved equivalent** (k-induction miter). Held-out set v2 (222 mutants from 9
  operators nobody tuned facts to): **222/222 resolved = 212 killed + 10 proved equivalent**
  ([`docs/DEEP_CERT.md`](docs/DEEP_CERT.md), [`docs/COMBINED_CERT.md`](docs/COMBINED_CERT.md)).
* **Physical.** Local TT GDS flow (LibreLane 3.1.0.dev4, the same version as `tt-gds-action@ttihp27a`, IHP sg13cmos5l, 8x4):
  GDS, official TT precheck (all 10 checks, including KLayout SG13CMOS5L DRC) and post-PnR gate-level PASS;
  Magic DRC 0, routing DRC 0, LVS clean, antenna 0; setup WNS +6.41 ns, hold WNS +0.260 ns at 20.8 ns; 20.5 % utilization
  ([`docs/GDS_SIGNOFF.md`](docs/GDS_SIGNOFF.md), [`docs/LOCAL_HARDENING.md`](docs/LOCAL_HARDENING.md)).
  GitHub Actions has been blocked by the account spending limit since 2026-11-10, so these are local results, not a CI run.
  The last CI GDS (2026-11-09, 6x4) still matches a local 6x4 rebuild exactly. RTL unchanged since 2026-11-02.

## The honest AI story
* An LLM agent wrote much of the design (the USB block, harnesses, firmware) under Harshitha's direction. Nothing was
  accepted on trust: independent models, known-answer vectors, mutation testing and proofs found real bugs, including
  a receiver resync bug in the AI-written USB block, a watchdog missed-fire bug and a CRC5 bit-order bug in the AI's
  own checker.
* **AI proposes, formal decides.** LLM-proposed firmware properties are kept only if SymbiYosys proves them; the
  formal tool rejected every false proposal.
* **Measured against a rule-based control.** `tools/isa_mine.py` mines per-instruction ISA facts with no AI. Under
  strict attribution (a kill counts for the LLM only if no non-LLM fact also makes it), **LLM-unique kills = 0**. The
  LLM rediscovers kills; it has not yet found one the rule-based miner misses. That is reported, not hidden.

## Known limits
* **No hardware test.** No chip or FPGA run; everything is simulation, formal and the GDS flow.
* USB full speed through Tiny Tapeout pads is electrically unproven; low speed is the safer claim.
* The USB tx→rx loopback proof is complete only for 0–2 byte payloads.
* PS/2 bidirectional: the device checks host inhibit before each frame, not before every bit. Formally characterized
  (`docs/ps2_inhibit_formal.md`): an inhibit that starts 1–3 ticks (10–30 µs) before a device → host frame's first CLK
  fall, or 1–5 ticks before a host → device frame's, is missed and that byte is lost. Older inhibits are proved honoured;
  the miss is kept as a reproducible counterexample.
* SWD: the ACK policy (retry on WAIT, ABORT on FAULT) runs in host software, as in CMSIS-DAP; SWCLK stops while the
  host decides.
* CAN is a transmitter with arbitration-loss detection plus a listen-only receiver (built, tested and proved, above); the host does bit stuffing and CRC-15. A full CAN node that ACKs needs on-chip CRC-15, which is an RTL change (see *CAN scoping* in `docs/PROTOCOLS.md`).
* GitHub Actions has been blocked by the account spending limit since 2026-11-10. The 8x4 GDS, precheck and post-PnR GL results are from a local rebuild that uses the same LibreLane version as the TT action (see `docs/LOCAL_HARDENING.md`).

## Architecture
```mermaid
flowchart LR
  host["Host MCU (RP2040)\nSPI master"] -- "ui[0..2] SCK/CS/MOSI" --> spi["Host SPI slave\n+ command decoder"]
  spi -- "uo[0] MISO" --> host
  spi --> imem["Program memory\n64 x 16 bit"]
  spi <--> fifo["TX / RX FIFOs\n4 deep each"]
  imem --> core["Engine core\nX, Y, OSR, ISR, LB, FLAG\nclock divider"]
  fifo <--> core
  core <--> mux{"uio pin mux"}
  usb["USB 1.1 device\nusb_rx / usb_tx / EP0"] <--> mux
  mux <--> pins["uio[0..7]\nUART / SPI / I2C pins\nor USB D+, D-, pull-up"]
  spi -- "0x06..0x08 USB status" --- usb
  sel["ui[3] USB enable\nui[4] low speed"] --> mux
```

| block | file | notes |
|---|---|---|
| top level, host SPI, synchronizers, pin mux | `src/project.v` | commands are listed in `docs/info.md` |
| engine | `src/pe_core.v`, `src/pe_fifo.v` | 8-opcode ISA, 0–15 tick delays, open-drain outputs |
| USB PHY and device | `src/usb_phy.v`, `src/usb_dev.v` | 48 MHz clock, 4 clocks/bit at FS, 32 at LS |
| assembler | `tools/peasm.py` | `firmware/*.pe` → 16-bit words |

## Pins (summary)
| pin | function |
|---|---|
| ui[0..2] | host SPI SCK, CS_N, MOSI |
| ui[3] | USB enable |
| ui[4] | USB low speed |
| uo[0] | host MISO |
| uo[1..7] | status: RX not empty, TX full, FLAG, HALTED, PC[2:0] |
| uio[0..7] | engine pins P0–P7. With USB enabled: uio[0]=D+, uio[1]=D−, uio[2]=1.5 kΩ pull-up drive |

The project clock is **48 MHz**, which full-speed USB requires. UART baud rates come from the 16-bit divider.

## Quick start
```
pip install cocotb==2.* ; # plus Icarus Verilog >= 12 (oss-cad-suite)
cd test && python run_cocotb.py                 # engine tests
TESTMOD=test_protocols python run_cocotb.py     # WS2812, 1-Wire, PS/2, SWD, JTAG, CAN
TESTMOD=test_usb python run_cocotb.py           # USB
cd ../formal && sby -f fw_swd.sby prove         # a protocol proof; formal/negctl.sh reruns its negative control
python3 tools/peasm.py firmware/swd.pe          # assemble
```
Demo on the TT demo board: `python3 demo/make_fw.py`, then copy `demo/tt_demo.py` and `demo/fw_words.py` to the RP2040
(simulated unmodified in `TESTMOD=test_demo`; not run on hardware, because no chip exists yet).

## Repo map
* `src/` RTL · `firmware/` protocol programs · `test/` cocotb tests and far-end models · `formal/` SymbiYosys proofs
* `tools/` assembler, mutation, invariant synthesis, certificate scripts · `docs/` datasheet and evidence
* [`docs/HISTORY.md`](docs/HISTORY.md): earlier README sections (research history, local-LLM experiments, NumGate)
* `PLAN.md`: plan and nightly status
