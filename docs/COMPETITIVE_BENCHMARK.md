# Competitive benchmark: what it takes to win the Jane Street protocol-emulator ASIC competition

Prepared 2026-10-31. Every comparable listed below was found and opened this session; URLs are given.
Competitor scores are based **only on their public READMEs**. We have not cloned or rerun their code, so treat
their claims as claims. Status: **NO-GO for publish** (Harshitha's call).

See also `docs/NOVELTY_LITERATURE.md` (25-paper literature review and recommended novelty directions).

## 0. What the judges say they want (primary source)
Jane Street blog, 10 Sep 2026: <https://blog.janestreet.com/protocol-emulator-asic-competition/>
* "We're particularly interested in projects with **unique functionality**, as well as those that demonstrate
  **novel approaches to design and verification methodologies**."
* Prize: "We'll pay to tape out the **most novel** designs". The goal is reprogrammable support for *new* protocols after fab,
  "not a UART block, an SPI block, and an I2C block on one die".
* Stretch goals named: **low-speed USB**, 10 Mbit Ethernet. Also suggested: JTAG, SWD, PS/2, CAN.
* "If you have access to an FPGA, consider using it to test your RTL."
* Verification techniques named: "formal methods, random constrained tests, **AI-assisted verification**". They add: "As AI-assisted
  chip design becomes more common, we believe verification will be an extremely important aspect".
* 6x4 tiles (~0.7 mm², "~1K logic cells per tile"). SRAM is suggested for instruction memory. 8x4 is possible later.
* Context: their previous puzzle (ASIC reverse engineering) drew about 400 submissions from 30+ countries, and favourite write-ups were
  featured on the blog: <https://blog.janestreet.com/asic-puzzle-results/>. **Write-up quality is visibly rewarded.**

## 1. Comparables

### 1a. Direct competitors (public repos for this same competition)
| entry | novelty | verification rigour | demo / hardware | presentation |
|---|---|---|---|---|
| **Tempo** (satyaammu93), <https://github.com/satyaammu93/jane-street-asic-2026> | Two independently paced engines with 64×24-bit writable imem. One engine captures pins plus a timestamp on an edge and signals the other to produce a timed output. Pad ownership; bounded waits with fault registers | README claims 31 unbounded core invariants ("not a proof of every protocol"), 24,000 randomized cycles vs a Python model, and 4,574 protocol checks on RTL **and the routed netlist** | **Routed 6x4 CMOS5L GDS** (macro 1289 × 711 µm). README says FPGA not performed and no USB; I2C repeated START and arbitration are not implemented | Requirement-by-requirement table mapped to the rules. Very judge-friendly |
| **SRAM-programmed protocol emulator** (WilliamZhang20), <https://github.com/WilliamZhang20/protocol-emulator> | Bytecode in **foundry SRAM** (the area trick the rules hint at). Two 16-slot real-time "action lanes" whose compound actions shift, sample, side-set, update a CRC/LFSR, count and delay in one step. Atomic pin claims, fair FIFO arbitration. SPI, I²C, JTAG and LS line patterns are all programs | `make verify`: lint, SRAM model test, cocotb including fuzz, a **GDS preflight** for SRAM placement/PDN, formal (FIFO ordering, GPIO ownership, lane admission, shared-resource safety), covers and **mutation testing** | No hardware is mentioned. A GDS configuration preflight is described | Dense, technical README |
| THICotPCotDUIF (smoothjazzchazz), <https://safaia.net/smoothjazzchazz/THICotPCotDUIF> (mirror) | Mirror shows only the TT template README | – | – | – |

### 1b. Tiny Tapeout standouts (silicon evidence)
| project | relevance | evidence |
|---|---|---|
| **USB CDC (Serial) Device**, Uri Shaked, 1x2 tiles, 48 MHz. <https://www.tinytapeout.com/chips/ttgf0p2/tt_um_urish_usb_cdc>, tester notes at <https://app.tinytapeout.com/projects/3479> | Shows that **a USB full-speed device through TT pads has enumerated on real silicon**. That directly answers our critique #2. Also on TT04 ("USB CDC (Serial)") | Silicon-proven list, ✅2 on GF0p2. Testers: "Device enumerated properly", UART loopback works. <https://tinytapeout.com/chips/silicon-proven/> |
| Two ports USB CDC device (TT06) | A second USB device proven in TT silicon | Silicon-proven list, ✅1 |
| TinyQV RISC-V SoC / "Asteroids" crowdsourced SoC (TTSKY25A, GF0p2) | The best-known TT "platform" project: a small CPU with peripherals contributed by others | Silicon-proven list, ✅8 / ✅4 |
| Register bank accessible through SPI and I2C (GF0p2) | Fixed-function SPI/I2C on TT | Silicon-proven list, ✅2 |

### 1c. Architectural references named by Jane Street
| reference | novelty | evidence |
|---|---|---|
| RP2040 PIO (Raspberry Pi) | The canonical programmable I/O: 4 state machines per block, 9-instruction ISA, side-set, autopush/pull | Mass-produced silicon |
| Open-source PIO in Verilog (Lawrie Griffiths, `lawrie/fpga_pio`), described at <https://jpralves.net/post/2023/05/25/fpga-rp2040-pio.html> | A spec-based re-implementation of the PIO | Runs "some programs" in simulation and on Blackice MX / ULX3S FPGAs; self-described as incomplete |
| TI PRU (Sitara) | A deterministic 32-bit RISC core for bit-banging. TI's FAQ says its feasibility depends on protocol speed and complexity: <https://e2e.ti.com/support/processors-group/processors/f/processors-forum/1241894/faq-can-the-pru-implement-my-interface-protocol> | Production silicon |

**Papers.** A search found no peer-reviewed paper specifically on a small programmable bit-bang protocol engine of this
kind. The closest arXiv hit is about CPU↔device programmed I/O (<https://arxiv.org/html/2409.08141v3>), which is not the same thing.
The design space is documented mainly by vendor manuals and hobby projects. That is an opening: a short, paper-style write-up would stand out.

## 2. Scores (0–5)
"–" means we could not assess it from public material.

| category | **ProtoEmu (us)** | Tempo | WilliamZhang20 SRAM PE | Uri USB CDC (TT) | RP2040 PIO (reference) |
|---|---|---|---|---|---|
| novelty | **3**: PIO-style engine + hard USB 1.1 device + formally proven firmware. The ISA itself is PIO-like | 3: dual engine, capture → timed output | **4**: compound action lanes, atomic pin claims, SRAM imem | 2: fixed function | 5: originator |
| verification rigour | **5**: unbounded firmware-protocol proofs on real RTL, USB FSM PDR proofs, 100 % line/toggle coverage, 22/23 mutants, GL = RTL over 15 k clocks, demo script in sim | 4: 31 unbounded invariants, randomized model compare, routed-netlist sim | 4: formal + fuzz + mutation + GDS preflight | – (not documented) | – |
| demo / hardware evidence | **1**: simulation only; no GDS yet | 2: routed GDS; no FPGA | 2: GDS preflight; no hardware mentioned | **5**: enumerates in silicon | 5 |
| functionality | **4**: UART 8N1/8E1, SPI 0–3, I2C with repeated start, clock stretching and multi-master arbitration, watchdog, USB LS/FS EP0 enumeration | 3: UART, SPI mode 0, I2C without repeated start or arbitration, capture/timing | 4: UART, SPI, I2C, JTAG, LS line patterns, CRC/LFSR in lanes | 2: USB-serial only | 5 |
| area / timing efficiency | **3**: ~27 % of 6x4 estimated, 2.61 ns logic depth vs 20.8 ns; flip-flop imem, not SRAM; not routed | 4: routed and closed at 50 MHz target per README | 4: SRAM imem; GDS preflight | 5: 1x2 tiles | – |
| presentation | **4**: dashboard, waveforms, honest limits, verification report | **5**: requirement-by-requirement table | 3 | 3 | 5 |
| AI / verification story | **5**: AI-written USB audited by line review, mutants and proofs, with bugs in the AI's own checker documented | – | – | – | – |
| **total (of 35)** | **25** | 21 + – | 21 + – | — | — |

**Reading the table.**
* We lead on verification and on the AI-assisted-design story, which are exactly the axes Jane Street emphasises.
* We lose on hardware or GDS evidence. Both direct competitors already show physical-flow results, and we have none.
* On novelty we are tied to slightly behind. WilliamZhang20's compound-action lanes are a more original ISA than our PIO-like one.

The prize is "most novel", so **novelty is the swing category**.

## 3. Gap-to-plan

### 3a. Top 5 actions, ranked by expected impact on judging
1. **Novelty feature: an on-chip "protocol checker / NumGate" mode (idea A below).** This is the swing category, and it fits Jane Street's
   debugging and reverse-engineering use case and their AI-verification theme. Effort is about 2 weeks.
2. **Physical evidence: GDS + precheck + STA + post-route GL from the TT GitHub Action.** Both competitors have it. It is free, but it
   **needs her OK for a public push** (or a private repo with Actions, if she prefers; also her call).
3. **FPGA bring-up with real USB LS enumeration on a PC, plus a logic-analyser capture of UART/SPI/I2C.** Moves demo from 1 to 3–4. Needs **money and her OK**
   (boards below). The Uri Shaked TT USB device shows TT pads can enumerate, which strengthens the case.
4. **Move instruction memory to IHP SRAM (or grow it to 256 words in the area freed), plus a second engine.** This closes the
   area/novelty gap with WilliamZhang20 and Tempo, and enables idea A. It needs SRAM macro integration and checking against the GDS preflight.
5. **A paper-style write-up**: a 6–8 page PDF/blog post ("Proving bit-banged firmware correct on the real core RTL; auditing an
   AI-written USB block"), plus a requirement-by-requirement table like Tempo's. This matches what the previous contest rewarded.

### 3b. Novelty ideas that fit our architecture
* **A. Inline protocol checker ("NumGate in silicon").** (The name is from NumGate (H. Venkatesh, *When the Checker Is Noisier Than the Model*, preprint 2026; [PDF](../paper/NumGate_Harshitha_Venkatesh.pdf), [code](https://github.com/harshitha-venkatesh-2204/NumGate)).) A second, small engine (or a mode of the existing one) runs a *monitor program* that
  watches pins instead of driving them. It checks protocol rules such as stuffing, parity, framing, I2C START/STOP legality and SPI CPOL/CPHA,
  and raises a violation flag with a timestamp and the PC. Monitor programs are generated from the same specs as our formal properties, so a
  property proven in SBY becomes a runtime checker in silicon. Use cases are a sniffer/anomaly detector for an LLM-generated or unknown device's
  traffic, and reverse engineering. Demo: the chip catches a deliberately buggy (AI-written) UART on the FPGA.
* **B. Self-hosted USB: the chip is its own programmer.** Add a USB bulk endpoint bridged to the engine FIFOs and the imem write port. A PC loads
  firmware and streams data with no RP2040 needed, and can switch protocols at runtime: USB→UART, then →SPI, then →I2C, without reset.
  This is the "runtime protocol switching" story, shown on stage with one cable.
* **C. Proof-carrying firmware toolchain + coverage-guided fuzzing.** The assembler emits an SBY harness for every user program (the
  `fw_*.sby` pattern, generalised), with protocol property templates and auto-generated helper invariants (`tools/fwinv.py`).
  New protocols written after fab come with a proof. Add coverage-guided ISA fuzzing (Verilator coverage feedback) against the
  golden model, and report the hole count over time.

Recommendation: **A + B** for the chip (they share the FIFO/imem plumbing), and **C** as the methodology headline.

### 3c. Week-by-week to the 18 Jan 2027 deadline
| week of | engineering | needs her OK / money |
|---|---|---|
| 2 Nov | Spec idea A (monitor ISA bits, violation register); SRAM macro study from the TT IHP SRAM examples; start the requirement table | Decide on FPGA board purchase; decide on push (private or public) |
| 9 Nov | Implement monitor mode in RTL + cocotb (UART/I2C violation catalogue); formal: violation flag iff rule broken | — |
| 16 Nov | FPGA port (Lattice UP5K / iCE40 or Gowin) of the current design; LS USB enumeration on Linux | Board must have arrived |
| 23 Nov | First GitHub Action run: GDS, precheck, STA, GL; fix density/antenna | Push |
| 30 Nov | Idea B: EP1 bulk ↔ FIFO/imem bridge; host Python tool; tests + invariants + mutants | — |
| 7 Dec | SRAM imem (or 256-word imem); re-run all proofs and coverage; second engine if area allows | — |
| 14 Dec | Idea C: assembler emits proof harness; coverage-guided fuzzer; LS loopback proof (inductive) | — |
| 21 Dec | FPGA demo video: runtime protocol switch over USB; monitor catches a buggy AI-written UART; logic-analyser captures | — |
| 28 Dec | Freeze RTL; full regression, GDS, STA, GL on final; area/timing table from the Action | Push |
| 4 Jan | Write-up (paper-style PDF + README + requirement table); COMPETITIVE_REVIEW refresh | — |
| 11 Jan | Buffer; dry-run submission checklist | **Final submit on her OK** (≥ 2 days before 18 Jan) |

### 3d. Costs needing Harshitha's approval (nothing has been bought)
| item | price | URL | why |
|---|---|---|---|
| Tiny Tapeout FPGA Development Kit (UP5K, demoboard-compatible, 2 PCBs) | €90.00 (+ shipping) | <https://store.tinytapeout.com/products/FPGA-Development-Kit-p813805747> | Same pinout and MicroPython SDK as the real TT demoboard, so `demo/tt_demo.py` runs unchanged. **Recommended** |
| iCEBreaker FPGA v1.1 (iCE40 UP5K) | $80 + $8 US shipping (Crowd Supply; ships 13 Nov 2026). 1BitSquared lists $79.95, out of stock | <https://www.crowdsupply.com/1bitsquared/icebreaker-fpga> | Fully open toolchain; Pmods for USB/logic analysis |
| Sipeed Tang Nano 9K (Gowin GW1NR-9, 8,640 LUT) | $14.99 | <https://shop.sipeed.com/store/tang-nano-9k> | Cheapest. Our ~10 k IHP cells likely need more than an UP5K's 5,280 LUTs, so the 9K (or Tang Nano 20K at $26.90) is the **capacity-safe** choice |
| USB breakout (22 Ω series, 1.5 kΩ pull-up) + cheap logic analyser | ~$10–20 | (not priced this session) | Real enumeration + captures |

Note on fit: the full design is about 10 k standard cells. That may not fit an UP5K (5,280 LUT). Plan: put the USB + one engine on the UP5K, or use the
Tang Nano 9K/20K for the full design. **Cheapest sensible set: Tang Nano 20K ($26.90) + TT FPGA kit (€90).**

## 4. Revised go/no-go
**NO-GO for publish or submit** (her decision stands). Engineering readiness: verification is competitive or leading. Physical evidence,
hardware and novelty are behind the two visible competitors. To get to "GO" we need, at minimum, actions 1–3 above.
