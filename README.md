# ProtoEmu: a programmable protocol-emulator ASIC with a hardware USB 1.1 device

**Tiny Tapeout · IHP 130 nm · 6x4 tiles · Apache-2.0** ·
entry for the [Jane Street protocol-emulator ASIC competition](https://blog.janestreet.com/protocol-emulator-asic-competition/)
(deadline 18 Jan 2027).

ProtoEmu is two things on one die:
1. **A PIO-style bit-bang engine.** Protocols are *firmware*, not fixed hardware. The same silicon runs UART TX/RX
   (8N1, 8E1), SPI master in modes 0–3, and I2C master (write, repeated-start read, clock stretching), loaded at
   run time over a host SPI port.
2. **A hardware USB 1.1 device**, low or full speed. It has NRZI, bit stuffing, CRC5/CRC16, and an endpoint-0 control
   pipe that enumerates (GET_DESCRIPTOR, SET_ADDRESS, SET_CONFIGURATION). It was written with an AI agent and
   checked by independent models, mutation testing and formal proofs. See [`docs/AI_USB.md`](docs/AI_USB.md).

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

## Waveforms (from the cocotb regression)
UART TX firmware:
![UART](docs/img/uart_tx.png)

SPI master, mode 0:
![SPI](docs/img/spi_master.png)

I2C master write on an open-drain bus:
![I2C](docs/img/i2c_write.png)

USB full speed: host SETUP + DATA0, then device ACK:
![USB](docs/img/usb_fs.png)

The demo-board script `demo/tt_demo.py`, run unmodified in simulation (`TESTMOD=test_demo`): firmware load over SPI,
UART "Hello from ProtoEmu", then USB enumeration. Full 3 ms run, then a 40 µs zoom on USB traffic:
![demo](docs/img/tt_demo.png)
![demo USB](docs/img/tt_demo_usb.png)

To regenerate the images:
```
cd test && VCD=/tmp/u.vcd COCOTB_TEST_FILTER=test_uart_tx python run_cocotb.py
tools/wave_png.py /tmp/u.vcd docs/img/uart_tx.png "UART TX" 60 "TX=bus[0]"
```

## Verification at a glance
Full report: [`docs/VERIFICATION.md`](docs/VERIFICATION.md). Skeptical self-review: [`docs/COMPETITIVE_REVIEW.md`](docs/COMPETITIVE_REVIEW.md).

| check | result (2026-10-30) |
|---|---|
| cocotb RTL: engine, firmware, host, watchdog, I2C multi-master | **21/21 PASS** |
| cocotb RTL: USB (FS/LS enum, errors, 200 random OUT, chapter-9, bus robustness) | **6/6 PASS** |
| `demo/tt_demo.py` run unmodified against the RTL (UART hello + USB enumeration) | **1/1 PASS** |
| gate-level sim on the yosys netlist with IHP sg13g2 cells | **21/21 + 6/6 + demo 1/1 PASS**; 15,000-clock pin trace identical to RTL |
| formal: core, FIFO | proven (k-induction) |
| formal: UART 8E1, SPI modes 0–3, I2C firmware running on the real core | **unbounded PASS**, covers PASS |
| formal: USB device FSM invariants D1–D11 (`usb_dev`) | **unbounded PASS** (ABC PDR) |
| formal: USB tx→rx loopback, full speed | **complete for 0–1 byte payloads**; 2-byte payloads to depth 302 (whole packet + idle); 8-byte bounded to step 244 of 562; low speed not formal |
| coverage (Verilator, line / toggle) | **100 % / 100 %** (264/264, 1948/1948; constant-by-construction bits excluded); was 97.2 / 96.3 |
| USB seeded errors | **22/23 killed**; the survivor (M09) is argued equivalent |
| area (yosys, typical corner) | 10,159 cells, 1,594 FFs, 152 k µm², about 27 % of 6x4 after a post-route factor |
| logic depth | ABC estimate 2.61 ns vs a 20.8 ns clock (not signoff STA) |

**Not yet verified:** GDS, DRC/LVS and signoff STA. These need the Tiny Tapeout GitHub Action
(see [`docs/GITHUB_ACTION.md`](docs/GITHUB_ACTION.md)). There has been no hardware or FPGA run.

## Quick start
```
pip install cocotb==2.* ; # plus Icarus Verilog >= 12 (oss-cad-suite)
cd test && python run_cocotb.py                 # 18 engine tests
TESTMOD=test_usb python run_cocotb.py           # 4 USB tests
cd ../formal && sby -f fw_uart.sby              # a firmware proof
python3 tools/peasm.py firmware/uart_tx.pe      # assemble
```
Demo on the TT demo board: `python3 demo/make_fw.py`, then copy `demo/tt_demo.py` and `demo/fw_words.py`
to the RP2040. It has not been run on hardware yet, because no chip exists.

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

## How AI was used
An LLM agent wrote large parts of this design under Harshitha's direction. It drafted the USB block
and the formal harnesses. Nothing it produced was accepted on trust. Every claim is backed by:
* independent reference models
* published known-answer vectors
* mutation testing
* formal proofs

Bugs found this way include:
* MISO timing
* FIFO overflow drops
* a stale FLAG that caused false framing errors
* a test race on the open-drain bus
* a bug in the AI's own USB checker (CRC5 bit order)

Details are in `docs/AI_USB.md`.

## Repo map
* `src/`: RTL
* `test/`: cocotb tests
* `formal/`: SymbiYosys proofs
* `tools/`: assembler, reference models, synthesis, mutation testing and plotting scripts
* `firmware/`: protocol programs
* `docs/`: datasheet, verification, submission notes
* `ref/`: the fixed-function UART from the first proof of concept
* `PLAN.md`, `COST.md`: plan and cost notes
