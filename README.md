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

## Protocols this chip runs (all firmware on the same, unchanged RTL)
The RTL was frozen on 2026-11-02. WS2812, 1-Wire and PS/2 were added on 2026-11-20 as programs only, which shows
the chip can be reprogrammed for protocols it was not designed for. Details and evidence: [`docs/PROTOCOLS.md`](docs/PROTOCOLS.md).

| protocol | firmware | far-end model in sim | RTL / gate-level | formal | firmware mutants killed |
|---|---|---|---|---|---|
| UART TX/RX 8N1, 8E1, echo | `uart_*.pe` | UART decoder/driver | PASS / PASS | 8E1 frame, unbounded | see `docs/DEEP_CERT.md` |
| SPI master, modes 0–3 | `spi_*.pe` | SPI slave | PASS / PASS | modes 0–3, unbounded | see `docs/DEEP_CERT.md` |
| I2C master (write, repeated-start read, clock stretching, multi-master arbitration) | `i2c_*.pe` | I2C slave | PASS / PASS | unbounded | see `docs/DEEP_CERT.md` |
| Bus monitors (UART, I2C, SPI 0–3 checkers) | `chk_*.pe` | protocol + fault injection | PASS / PASS | monitor never drives, unbounded | see `docs/COMBINED_CERT.md` |
| **WS2812 / NeoPixel** *(new)* | `ws2812.pe` (12 words) | 8-LED chain, datasheet windows on every pulse | PASS / PASS | bit timing W1–W4, unbounded k-induction | 42/44 (2 argued equivalent) |
| **1-Wire master** *(new)* | `onewire.pe` (28 words) | DS18B20-style slave, ROM + scratchpad, CRC-8, sample-point probes | PASS / PASS | pulse widths + recovery O1–O5, unbounded k-induction | 76/84 (8 idle-latency survivors, argued equivalent) |
| **PS/2 device → host** *(new)* | `ps2_device.pe` (35 words) | PS/2 host: framing, odd parity, CLK/DATA timing, inhibit | PASS / PASS | frame + parity + CLK phases P1–P4, unbounded k-induction | 104/117 (13 survivors, not yet triaged) |
| USB 1.1 device LS/FS | fixed RTL (`usb_*.v`) | host model + chapter-9 | PASS / PASS | FSM invariants, 0–2 byte loopback | 488/509 RTL mutants |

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

| check | result (2026-11-01) |
|---|---|
| cocotb RTL: engine, firmware, host, watchdog, I2C multi-master | **23/23 PASS** (incl. fuzz fault kinds vs golden model) |
| cocotb RTL: USB (FS/LS enum, errors, 200 random OUT, chapter-9, bus robustness, D+/D- skew + clock drift, clean-edge resync at ±2 % drift, SYNC acceptance) | **9/9 PASS** |
| cocotb RTL: protocol monitor + fuzzer closed loop | **14/14 PASS**; the intermittent failure was a test-bench bug, fixed; 63/63 random seeds pass (VERIFICATION §9) |
| `demo/tt_demo.py` run unmodified against the RTL (UART hello + USB enumeration) | **1/1 PASS** |
| gate-level sim on the yosys netlist with IHP sg13g2 cells | **test 22/22 (+1 RTL-only skip), usb 9/9, monitor 14/14, demo 1/1 PASS** (2026-11-01 netlist) |
| formal: core, FIFO | proven (k-induction) |
| formal: FUZZ with P=0 is output-identical to the unfuzzed core (any 64-word program) | **unbounded PASS** (ABC PDR, 337 s); vacuity check without the P=0 assumption FAILs as expected |
| formal: UART 8E1, SPI modes 0–3, I2C firmware running on the real core | **unbounded PASS**, covers PASS |
| formal: USB device FSM invariants D1–D15 (`usb_dev`; D12/D13 prove the coverage-excluded bits constant, D14 bus turnaround, D15 every data packet carries a CRC16) | **unbounded PASS** (ABC PDR, 21 s) |
| formal: watchdog W1–W4 (never early, never missed, off when 0, sticky bit only by a fire) | **unbounded PASS** (k-induction); found and fixed a missed-fire bug |
| formal: USB tx→rx loopback, full speed | **complete for 0–2 byte payloads**; 8-byte bounded to step 244 of 562 (run before the 2026-10-30 receiver fix, not repeated); low speed not formal |
| coverage (Verilator, line / toggle) | **100 % / 100 %** (304/304, 2404/2404, all 4 test modules merged; only the unreachable opcode `default` is excluded) |
| USB seeded errors | **23/24 killed** (M24 added 2026-10-30 for the skew bug); the survivor (M09) is argued equivalent |
| USB automated operator mutation (`tools/mutate_usb_auto.py`, 509 mutants of usb_phy.v + usb_dev.v) | **488/509 killed (95.9 %)**; of the 21 survivors 4 are formally PROVEN equivalent (Yosys equiv_induct), 2 are unreachable by the D15 proof, 12 are argued equivalent, 3 are ±1-clock timing changes inside spec tolerance (`docs/usb_mutants_auto_triage.md`) |
| GDS / signoff (TT `tt-gds-action`, IHP sg13cmos5l, 6x4, CI run 41570586430, 2026-11-02 config) | **gds PASS, precheck PASS (0 errors), post-PnR GL PASS**; DRC 0, LVS clean, antenna 0, **0 max-cap / 0 max-slew violations** (119 max-fanout warnings) (`docs/GDS_SIGNOFF.md`) |
| area (post-route) | 13,233 std cells (3,615 hold buffers), **27.3 % utilization** of the 6x4 core |
| timing (OpenROAD STA, all corners) | 20.8 ns clock: setup WNS **+6.62 ns**, hold WNS **+0.27 ns** (fast corner), 0 violations |

GDS, precheck and post-PnR GL last ran green in the Tiny Tapeout GitHub Action on 2026-11-09 (6x4). The RTL has not
changed since 2026-11-02. There has been no hardware or FPGA run.

## Quick start
```
pip install cocotb==2.* ; # plus Icarus Verilog >= 12 (oss-cad-suite)
cd test && python run_cocotb.py                 # 23 engine tests
TESTMOD=test_protocols python run_cocotb.py     # WS2812, 1-Wire, PS/2 (firmware-only protocols)
TESTMOD=test_usb python run_cocotb.py           # 7 USB tests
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

## Novelty: monitor, fuzzer, proof-carrying firmware (2026-10-31)
ProtoEmu can also *check* a bus and not just emulate it:
- **Monitor mode.** Pins are forced high-Z, which is proven formally. CHK instructions (EXPECT/WITHIN/VIOL) latch the first violation's code, PC and timestamp. Checker firmware covers UART, I2C and SPI modes 0–3. 21/23 checker mutants are killed.
- **FUZZ.** Seeded, reproducible bit-flip injection with an exact fault counter, proven formally. The rate test lands within 1σ of the expected count. In the closed loop the monitor caught every corrupted frame.
- **Proof-carrying firmware.** `tools/pcprove.py`, with a scripted proposer (no LLM), proved 125 of 129 proposed properties. Those properties killed 23 % of program mutants.

### AI-driven property proposal (local LLM)
Local-LLM proposer (Qwen2.5-Coder-7B Q4_K_M through llama.cpp on CPU, bound to 127.0.0.1 only, no API, key or cloud): `tools/pcasm_llm_propose.py`, same harness and mutants as pcprove. On the same 7 programs it made 131 proposals. 94 passed the syntax check, 40 were PROVED, 24 were refuted with a counterexample, 14 were BOUNDED, 14 were rejected as tautologies and 2 as vacuous, with 0 timeouts. Accepted properties killed **4/137 (3 %)** of mutants, against 31/137 (23 %) for the scripted proposer, and none that the script missed. The 3B model did worse: 9 accepted, 1/137 killed. Formal rejected every false proposal. The LLM is weaker than the script but adds timing/relational properties. **v2 (grammar, few-shot, 3 samples, cex repair):** 130 PROVED of 287 valid, and **16/137 (12 %)** mutants killed. Scripted ∪ LLM kills 32/137, with one new kill. Counterexample repair and the targeted proposer did not add kills. Details and reproduction are in `docs/pcasm_llm_results.md`.

Area cost: +717 cells (+6.5 %, 162 k µm²), still about 29 % of 6x4. Details are in [`docs/MONITOR_FUZZ_PCF.md`](docs/MONITOR_FUZZ_PCF.md).

## Connection to NumGate (preprint)
ProtoEmu's verification method comes from the author's own preprint, [NumGate](paper/NumGate_Harshitha_Venkatesh.pdf):
*When the Checker Is Noisier Than the Model: Measuring Number Faithfulness in LLM-Written Business Notes* (H. Venkatesh, 2026).
The code is at [github.com/harshitha-venkatesh-2204/NumGate](https://github.com/harshitha-venkatesh-2204/NumGate), and the citation is in [CITATION.cff](CITATION.cff).
NumGate checks the numbers in LLM-written business notes, not hardware. What carries over is its method, which is that an AI writes something, a mechanical checker gates it, and the checker itself is measured.

| NumGate idea | ProtoEmu counterpart |
|---|---|
| Seed realistic errors and measure what the checker catches | `tools/mutate_usb.py` puts 24 plausible LLM-style RTL errors through the USB tests and kills 23 (the survivor, M09, is equivalent). Results: [docs/AI_USB.md](docs/AI_USB.md). |
| A rule-based gate checks every claim against a source of truth | The on-chip monitor/checker mode is "NumGate in silicon" (Direction 1). It checks live bus traffic against the protocol. See [docs/MONITOR_FUZZ_PCF.md](docs/MONITOR_FUZZ_PCF.md). |
| The model proposes and the checker decides | In Direction 3, proposers suggest firmware properties and SymbiYosys proves or rejects each one. See [docs/pcasm_llm_results.md](docs/pcasm_llm_results.md). |
| Report the checker's own precision, not just raw rates | Every proposer is scored by accepted proofs **and** by mutants killed, not by proposal count. |

To be clear about the Direction 3 result, the **scripted proposer outperforms the local LLM**. It gets 125/129 properties accepted and kills 31/137 mutants (23%).
The 7B LLM gets 40/131 accepted and kills 4/137 (3%). The LLM is an honest baseline, not the headline. v2 raises it to 16/137, and the hybrid reaches 32/137. A final combined certificate (all 501 scripted, trace and LLM facts re-proved together, every mutant checked at one depth of 12) confirms 32/137 vs 31/137 scripted-only; the one extra kill comes from a trace-mined fact, and LLM facts add 0 unique kills at depth 12 ([docs/COMBINED_CERT.md](docs/COMBINED_CERT.md)). A deeper certificate at BMC depth 80 with a CFG-edge fact reaches **123/137**; rechecking survivors with survivor-guided LLM, hand and mined post-set facts, then BMC depth 100, reaches **135/137** (2 survivors, both now proved equivalent by k-induction, so 135/135 non-equivalent mutants are killed). Under strict attribution **LLM-unique kills = 0**: the LLM facts rediscover 6 kills, but a non-LLM fact also catches each one. 33 of the kills are internal-state detections on mutants with no pin divergence within 30 cycles. All DISTINGUISHABLE mutants are dead. See [docs/DEEP_CERT.md](docs/DEEP_CERT.md). On a **held-out mutant set v2** (222 mutants from 9 new operators, checked with the existing facts at depth 40, none tuned to v2): **98/222 killed at depth 40, LLM-unique = 8 (strict)**. After a survivor-guided LLM pass and a strict depth-80 recheck: **119/222 killed, LLM-unique = 16 (strict)**. Of the 103 survivors, 65 are DISTINGUISHABLE (real missed bugs), 27 EQUIV-BOUNDED, 11 UNKNOWN, 0 EQUIV-PROVED. None is counted as equivalent ([docs/COMBINED_CERT.md](docs/COMBINED_CERT.md)). Giving the LLM the miter counterexample traces (llm_v2cex) added 0 kills. Deterministic per-instruction **ISA-semantics facts** (422/422 proved, NON-LLM), a depth-120 recheck and lockstep k-induction equivalence proofs (state invariants, controls fail as expected) bring v2 to **208/222 killed, plus 10 EQUIV-PROVED = 218/222 (98 %)** (Nov 19). The 4 survivors left are EQUIV-BOUNDED chk_uart stop-bit mutants, now being rechecked at depth 92. A multi-instruction LLM pass (llm_multi) found 1 reproducible own-kill, but the NON-LLM isa facts kill that mutant too. The re-attribution is complete: all 16 former LLM-unique kills are also caught by a NON-LLM isa fact, so **strict LLM-unique = 0** (16 against the pre-isa non-LLM pool).

## Novelty update (2026-11-01)
The FUZZ instruction now injects four fault kinds from silicon: data flip, start/stop-bit flip, dropped drive (lost ACK), and a one-tick glitch (edge-timing shift). A formal miter proves P=0 is exactly the original program, and the on-chip monitor flags injected start/stop faults with its own violation codes with zero false alarms.
