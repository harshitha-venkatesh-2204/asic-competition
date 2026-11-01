# Novelty literature review: unconventional chip-design ideas for ProtoEmu

Prepared 2026-10-31. Every paper below was found in a search this session, and its URL or DOI resolved in the search results.
"MIT" marks MIT CSAIL/MTL work. **Authors were checked on 2026-10-31** against Crossref (DOIs) and the arXiv abstract pages. All named authors match. Two were corrected: #4's venue is LATS 2018 (IEEE Latin-American Test Symposium) and its full title now reads "A synthesis toolset of…". Not machine-checked: #14 (Hur et al.), #15 (Chen et al.) and #18 (Zhang, Tehranipoor), whose first authors come from the linked PDF/slides only.

## 1. Papers (25)

### A. Runtime verification and monitor circuits
| # | paper | summary | why it inspires us |
|---|---|---|---|
| 1 | Jakšić, Bartocci, Grosu, Kloibhofer, Nguyen, Ničković, *From Signal Temporal Logic to FPGA Monitors*, MEMOCODE 2015. <https://doi.org/10.1109/memcod.2015.7340489> | Compiles temporal-logic assertions (past and bounded-future operators) into FPGA runtime monitors. One case study is **the SPI protocol** | Direct precedent for turning our SBY protocol properties into an on-chip checker |
| 2 | Todman, Stilkerich, Luk, *In-circuit temporal monitors for runtime verification of reconfigurable designs*, DAC 2015. <https://doi.org/10.1145/2744769.2744856> | Low-overhead monitor circuits built from shift registers and memory that run at the speed of the design they monitor | Shows a monitor can be cheap: it fits in our area budget |
| 3 | Alatoun, Saxena, Alenazi, Vemuri, *A Survey on Assertion-Based Hardware Monitor Synthesis*, Chips (MDPI), May 2026. <https://doi.org/10.3390/chips5020012> | Survey of synthesising SVA/PSL assertions into hardware monitors for debug, post-silicon validation and runtime checking | Up-to-date related-work anchor for our write-up |
| 4 | Macieira, Barros, *TDevCGen: A synthesis toolset of HW/SW communication protocol monitors from high-level specifications*, LATS 2018. <https://doi.org/10.1109/latw.2018.8349686> | A small DSL to describe a protocol, which generates monitors; demonstrated on a UART and an Ethernet chip | Model for a "protocol spec → monitor program" compiler |
| 5 | Straka, Tobola, Kotásek, *Checker Design for On-line Testing of Xilinx FPGA Communication Protocols*, DFT 2007. <https://doi.org/10.1109/dft.2007.21> | A formal protocol language generates synthesizable VHDL checkers | Older precedent. Our twist: the checker is **firmware**, loadable after fab |

### B. Formal guarantees and AI/LLM-generated hardware
| # | paper | summary | why |
|---|---|---|---|
| 6 | **MIT**: Choi, Vijayaraghavan, Sherman, Chlipala, Arvind, *Kami: a platform for high-level parametric hardware specification and its modular verification*, ICFP 2017. <https://doi.org/10.1145/3110268> | A Coq framework that proves Bluespec-style hardware correct (an infinite family of RISC-V multicores) and extracts it to FPGA | Inspires "proof-carrying firmware": every program loaded comes with a machine-checked proof against the core |
| 7 | Kande et al., *(Security) Assertions by Large Language Models*, IEEE TIFS 2024. arXiv <https://arxiv.org/abs/2306.14027> | Evaluates LLMs writing SystemVerilog security assertions and scores them against golden assertions | Our AI story: LLM proposes properties, formal tools and mutants judge them |
| 8 | Kang, Liu, Bany Hamad, Suhaib, Ren (NVIDIA), *FVEval: Understanding Language Model Capabilities in Formal Verification of Digital Hardware*, 2024. <https://arxiv.org/abs/2410.23299> | Benchmark for LLMs generating assertions and reasoning about RTL | Cite it to frame the "AI writes, formal checks" pipeline |
| 9 | Liu et al. (NVIDIA), *VerilogEval*, 2023. <https://arxiv.org/abs/2309.07544>; v2: <https://arxiv.org/abs/2408.11053> | LLM Verilog benchmark; ~63 % pass for GPT-4o on spec-to-RTL | Evidence that AI RTL needs independent verification, which motivates our audit |
| 10 | Lu et al., *RTLLM*, 2023. <https://arxiv.org/abs/2308.05345> | NL → RTL benchmark: syntax, function, quality | Same |
| 11 | Blocklove, Garg, Karri, Pearce, *Chip-Chat*, MLCAD 2023. <https://arxiv.org/abs/2305.13243> | The first conversationally designed chip taped out on SKY130 (through Tiny Tapeout) | The closest precedent for an AI-assisted TT tapeout. We add formal audit and mutation testing |
| 12 | Thakur et al., *AutoChip*, 2023. <https://arxiv.org/abs/2311.04887> | An LLM loop repairs HDL using compiler and simulation feedback | Contrast: our loop's feedback is **proofs and mutants**, not just simulation |

### C. Hardware fuzzing
| # | paper | summary | why |
|---|---|---|---|
| 13 | Laeufer, Koenig, Kim, Bachrach, Sen (UC Berkeley), *RFUZZ: coverage-directed fuzz testing of RTL on FPGAs*, ICCAD 2018. <https://doi.org/10.1145/3240765.3240842> | Mux-toggle coverage-guided RTL fuzzing, FPGA-accelerated | Template for our coverage-guided ISA fuzzer |
| 14 | Hur et al., *DifuzzRTL*, IEEE S&P 2021. <https://lifeasageek.github.io/papers/jaewon-difuzzrtl.pdf> | Register-coverage differential fuzzing against a golden model; 16 CPU bugs | We already have a golden model (`tools/pe_model.py`). Add coverage feedback |
| 15 | Chen et al., *HyPFuzz: formal-assisted processor fuzzing*, USENIX Security 2023. <https://www.usenix.org/system/files/sec23_slides_chen-chen.pdf> | Formal tools reach coverage points that fuzzing misses | Matches our SBY + cocotb hybrid; cite as methodology |

### D. Hardware security (MIT-heavy)
| # | paper | summary | why |
|---|---|---|---|
| 16 | **MIT**: Gassend, Clarke, van Dijk, Devadas, *Silicon Physical Random Functions*, ACM CCS 2002. <https://doi.org/10.1145/586110.586132> | Introduced PUFs: per-chip fingerprints from manufacturing variation | Stretch: a chip-unique ID for authenticated firmware load |
| 17 | **MIT** (Chandrakasan coauthor), *A 1.54-mm², 264-GHz Wake-Up Receiver With Integrated Cryptographic Authentication*, IEEE JSSC 2023. <https://doi.org/10.1109/jssc.2023.3332504>; news: <https://news.mit.edu/2023/miniscule-device-could-help-preserve-battery-life-0424> | Ultra-low-power receiver that only wakes on an authenticated token, preventing denial-of-sleep attacks | Idea: an **authenticated command/firmware-load channel** so a hostile bus can't reprogram the engine |
| 18 | Zhang, Tehranipoor, *RON: an on-chip ring oscillator network for hardware Trojan detection*, DATE 2011. <https://past.date-conference.com/proceedings-archive/2011/DATE11/PDFFILES/12.6_2.PDF> | Distributed ring oscillators act as power sensors that reveal Trojans | Security framing for a monitor. Ring oscillators are risky in the TT digital flow (combinational loops) |

### E. Learning protocols, emerging computing and fabrics
| # | paper | summary | why |
|---|---|---|---|
| 19 | Jeppu, Melham, Kroening, O'Leary, *Learning Concise Models from Long Execution Traces*, DAC 2020. <https://arxiv.org/abs/2001.05230> | Learns finite-state models from long hardware/software traces | Idea: the chip **records** an unknown bus and a host tool **learns** the protocol FSM, then emits firmware |
| 20 | Marcovich, Grumberg, Nakibly, *PISE: Protocol Inference using Symbolic Execution and Automata Learning*, BAR 2023. <https://doi.org/10.14722/bar.2023.23002> | L*-style learning of protocol state machines | Same direction: active learning, where the chip probes the device |
| 21 | Alaghi, Hayes, *Survey of Stochastic Computing*, ACM TECS 2013. <https://doi.org/10.1145/2465787.2465794> | Computing with random bitstreams built from LFSRs | Our engine already has an LFSR/CRC. Random bitstreams make good **fault and jitter injectors** |
| 22 | Podobas, Sano, Matsuoka, *A Survey on Coarse-Grained Reconfigurable Architectures from a Performance Perspective*, IEEE Access 2020. <https://arxiv.org/abs/2004.04509> | CGRA design-space survey | Frames multi-lane engines (the Zhang competitor) in the literature |
| 23 | Davies et al., *Advancing Neuromorphic Computing With Loihi*, Proc. IEEE 2021. <https://doi.org/10.1109/jproc.2021.3067593> | Event-driven, spike-message cores that work only when events arrive | Idea: event-driven sleep/wake on pin edges; events stamped with time |
| 24 | **MIT**: Feldmann, Samardzic, …, Devadas, Sanchez, *F1: a programmable FHE accelerator*, MICRO 2021. <https://arxiv.org/abs/2109.05371> | Programmable accelerator whose compiler statically schedules decoupled data movement | Lesson: make the timing compiler-visible. Our assembler could prove cycle-exact timing per program |
| 25 | **MIT**: Feldmann, Golden, Yang, Emer, Sanchez, *Azul*, MICRO 2024. <https://people.csail.mit.edu/emer/media/papers/2024.10.micro.azul.pdf> | Keeps data in distributed on-chip SRAM to avoid memory traffic | Supports moving instruction memory into SRAM macros |

Open-silicon context: Venn et al., *Tiny Tapeout: A Shared Silicon Tapeout Platform* (TechRxiv 2024) <https://doi.org/10.36227/techrxiv.172055642.27780676/v1>; *From RTL to Prompt Coding* (2026) <https://arxiv.org/abs/2601.13815>.

## 1b. Community (X & Reddit, plus notable open-source projects)
⚠️ Social-media items are **unverified** claims by their posters. Dates are post dates in UTC. All of this was read only; nothing was posted, liked or signed into.

| # | source | what it is | idea for ProtoEmu |
|---|---|---|---|
| C1 | X, @DamirWallener, 2026-10-02. <https://x.com/DamirWallener/status/2106062073516155240> | Claims a tool that captures serial buses with full injection and custom protocol definitions, and "figures out dozens of fake protocols invented specifically to test" (unverified; product not identified) | Confirms appetite for **capture + inject + infer unknown protocols**, which supports Learn mode (#4) and the fuzzer (Direction 2) |
| C2 | X, Harmonic "Aristotle" for C/Verilog, reported 2026-10-27/28, e.g. @praxisvectorai <https://x.com/praxisvectorai/status/2115450054404378807>, @Shadowfetch <https://x.com/Shadowfetch/status/2115177600767414761> | Posts say Aristotle now proposes properties for Verilog and returns machine-checked proofs or counterexamples, usable in CI (unverified; we have not used it) | Strengthens Direction 3 ("AI proposes, formal disposes"). Using it likely needs **sign-up, so her OK first**. Cite it as current context only |
| C3 | Reddit r/FPGA, u/Other-Biscotti6871, 2026-09-20, in "protocol emulator ASIC competition". <https://www.reddit.com/r/FPGA/comments/1wkn4lj/protocol_emulator_asic_competition/> | Suggests looking at the **P4 language** (programmable packet processing) and a "protocol compiler/synthesizer" | Idea: a P4-style **declarative protocol description** (fields, framing, CRC) compiled to ProtoEmu firmware *and* its monitor/proof. Fits Direction 3 |
| C4 | Reddit r/chipdesign, u/fishslinger, 2026-09-12. <https://www.reddit.com/r/chipdesign/comments/1wedgsf/anyone_looking_at_this_jane_street_protocol/> | Another entrant, planning to test on an Artix-7 | Competition signal: FPGA validation is expected |
| C5 | Reddit r/embedded, 2025-03-27. <https://www.reddit.com/r/embedded/comments/1jl2mr0/>; projects: tana/pico_usb_sniffer <https://github.com/tana/pico_usb_sniffer>, angeloINTJ/USBSnifferPIO_RP2040 <https://github.com/angeloINTJ/USBSnifferPIO_RP2040>, ataradov/usb-sniffer-lite | RP2040 PIO **passive USB LS/FS sniffers**: 8× oversampling, NRZI/unstuff/CRC5/CRC16 decode, pcap output | We already have a USB PHY with CRC checks, so a **passive USB sniff mode** (rx only, never drives, timestamps) is cheap and fits Direction 1. As the angeloINTJ FAQ notes, a fixed USB peripheral cannot passively observe a bus; ours could |
| C6 | Glasgow Interface Explorer (open-source, Catherine "whitequark" et al.). <https://glasgow-embedded.org/en/intro.html>, applets <https://glasgow-embedded.org/en/applets/index.html> | FPGA protocol multitool with 40+ applets, including **`jtag-pinout`** (auto-discovers JTAG pins), analyzers and a built-in cycle-accurate logic analyser | Idea: **auto-discovery mode**, run as firmware: probe pins to find JTAG TDO/TDI or a UART baud rate (autobaud from edge timing). That is very "reverse engineering", which is Jane Street's stated use |
| C7 | Reddit r/FPGA "IC design ideas", 2026-06-10. <https://www.reddit.com/r/FPGA/comments/1u2e6my/ic_design_ideas/> | Commenters note ~1k gates per TT tile; suggest PDM/DDS/CORDIC, a one-bit PUF and AES | The area reality check. The "One Bit PUF" on TT GF0p2 (<https://app.tinytapeout.com/shuttles/ttgf0p2>) shows PUF experiments do get submitted to TT, though without a silicon confirmation listed |
| C8 | X, @gojimmypi, 2026-10-20/22. <https://x.com/gojimmypi/status/2112885069144825955> | A hobbyist bringing up a 48 MHz USB bootloader on an FPGA: timing closure at 48 MHz failed over 100 seeds, and a Thunderbolt port caused ACK errors | Practical warning for our FPGA USB demo: use LS (1.5 Mb/s) first, and go through a USB hub |

## 2. The most transferable ideas, mapped to ProtoEmu
The author's own preprint underlies the AI-assisted verification angle (seeded errors, an AI that proposes and a checker that decides, checker precision): NumGate (H. Venkatesh, *When the Checker Is Noisier Than the Model*, preprint 2026; [PDF](../paper/NumGate_Harshitha_Venkatesh.pdf), [code](https://github.com/harshitha-venkatesh-2204/NumGate)). See README "Connection to NumGate".
Ranked by novelty impact / effort. Area estimates are ours, unverified until synthesis.

| rank | idea (papers) | ProtoEmu feature | novelty | effort / area | feasible by 18 Jan? |
|---|---|---|---|---|---|
| 1 | Spec-to-monitor synthesis (1–5) | **Monitor mode**: the engine runs a *checker program* on input pins and latches violation code, PC and timestamp. Checkers are compiled from the same properties we prove in SBY | High: a loadable protocol checker in silicon, not hard-wired | ~2 wk; small (~300–600 cells: violation register, timestamp, a few opcodes) | Yes |
| 2 | Stochastic bitstreams + hardware fuzzing (13–15, 21) | **In-silicon protocol fuzzer / fault injector**: an LFSR-driven op flips bits, stretches or shortens bit periods, drops ACKs or jitters edges with a programmable probability. The chip stress-tests the *device* | High, and very demo-able ("the chip fuzzes a sensor") | ~1–1.5 wk; small (LFSR exists) | Yes |
| 3 | Kami + LLM assertions (6–8, 11) | **Proof-carrying firmware toolchain**: the assembler emits SBY obligations per program; an LLM drafts properties; mutants and proofs accept or reject them; we report the LLM property hit-rate | High for the "verification + AI" judging axes; zero silicon area | ~2 wk | Yes |
| 4 | Trace-learned protocols (19, 20, 23) | **Learn mode**: capture timestamped edge events into the FIFO; a host tool infers framing/FSM and emits ProtoEmu firmware | Very high, but research-grade | Capture: ~1 wk. Inference tool: open-ended | Capture yes; learning only as a demo on UART/SPI |
| 5 | Authenticated wake/command (17), PUF (16) | Firmware-load **MAC check** (e.g. a lightweight keyed CRC/LFSR tag, not crypto-strong) plus a lock bit | Medium; good security story | ~1 wk; MAC ~200–400 cells. A real PUF is **not** recommended (loops/precheck risk) | MAC yes; PUF no |
| 6 | Compiler-visible timing (24) | Assembler proves cycle-exact bit timing for each program (a WCET table in the docs) | Medium | ~3 days | Yes |
| 7 | Event-driven operation (23) | Wait-for-edge clock-gate/sleep + event counter | Low for judges | ~3 days | Yes, low value |
| 4b | Community: passive sniffing + auto-discovery (C1, C5, C6) | **Passive USB sniff mode** (reuse the PHY, rx-only) + **autobaud / JTAG pin-finder** firmware | High: a reverse-engineering demo the judges directly asked for | Sniff ~1 wk, small; autobaud is firmware only | Yes |
| 3b | Community: P4-style protocol description (C3) + AI provers (C2) | One `.proto` spec generates firmware + monitor + SBY proof | High for the methodology story | Folds into Direction 3 | Yes (toolchain) |
| 8 | SRAM / distributed memory (25) | IHP SRAM instruction memory | Low novelty, high area value | ~1–2 wk, macro integration risk | Maybe |

## 3. Recommended directions (build next)

### Direction 1: "Verifier on a chip": a loadable protocol-monitor mode (papers 1–5)
*Sketch.* New `MON` mode bit. In this mode the pin outputs are forced to high-Z and the engine executes a checker program. New ops:
* `EXPECT pin, val` (violation if the pin differs);
* `WITHIN n` (bounded-time window for the next edge);
* `VIOL code`.

Hardware: 8-bit violation code, 16-bit timestamp counter, latched PC, sticky status bit and IRQ to `uio`. Firmware library: UART framing/parity, I2C START/STOP/ACK legality, SPI CS-framed bit count.
*Verification.*
* (a) SBY: `viol_flag` is raised iff the trace violates the property, proven per checker against an abstract protocol model.
* (b) Monitor mode never drives pins (unbounded invariant).
* (c) cocotb: replay good and mutated traffic (from Direction 2 or the Python model); expect zero false positives and 100 % detection on a fault catalogue.
* (d) New mutants on the monitor logic.

Demo: an AI-written buggy UART on the FPGA gets caught live.
*Timeline.* Nov 2–15 RTL + tests; Nov 16–22 proofs + mutants.

### Direction 2: Chip-as-fuzzer: programmable fault injection (papers 13–15, 21)
*Sketch.* A `FUZZ p, kind` op uses the existing LFSR. With probability p/256 the next emitted bit is corrupted. Kinds: flip, period ±k%, drop ACK, glitch pulse, and duplicate byte. The seed is programmable, so runs are reproducible. A counter records the injected faults.
*Verification.*
* (a) Formal: with p = 0 the output equals the original program's output (non-interference, proven by an equivalence miter).
* (b) Formal: the number of injected faults equals the counter value.
* (c) cocotb: statistical test that the injection rate is ≈ p; the seed is reproducible.
* (d) Closed loop: Direction 1's monitor detects every injected fault.

The two directions verify each other, which makes a strong story.
*Timeline.* Nov 23–Dec 6.

### Direction 3: Proof-carrying firmware with LLM-proposed properties (papers 6–8, 11–12)
*Sketch.* `tools/pcasm.py` generalises `fw_*.sby`: assemble → emit a harness → LLM drafts properties and helper invariants → SBY proves → mutation testing confirms the properties are non-vacuous → a signed manifest records the program hash and proven properties. Report per-protocol property counts and the LLM acceptance rate (how many proposed properties were false or vacuous). Add coverage feedback to the ISA fuzzer, reporting coverage holes over time (RFUZZ/DifuzzRTL style).
*Verification.* The tool is its own evidence: tables of proven, rejected and vacuous properties. A CI target re-proves all shipped firmware.
*Timeline.* Dec 7–20, in parallel with FPGA work. Write-up Jan 4–10.

**Direction 1 extension (from the community survey):** add a passive USB sniff mode and autobaud/JTAG-pin-finder firmware (C5, C6), Dec 1–6. Taken together, Directions 1 and 2 plus these give a "reverse-engineering toolkit on a chip" (observe, check, fuzz, discover).
**Direction 3 extension:** a P4-style declarative protocol spec (C3) as the single source of firmware, monitor and proof.

Stretch (MIT-flavoured): Direction 5's authenticated firmware load (inspired by Chandrakasan's authenticated wake-up receiver and Devadas's PUF work), only if area and time remain after Dec 20.

## 4. MIT-flavoured items
* Kami (Chlipala/Arvind, CSAIL) → proof-carrying firmware.
* PUFs (Devadas, CSAIL) and the authenticated wake-up receiver (Chandrakasan, MTL/EECS) → authenticated firmware load.
* F1/Azul (Sanchez/Emer, CSAIL) → compiler-visible timing and SRAM instruction memory.

We did not find an MIT paper on programmable I/O or protocol engines specifically.

## 5. Build status (2026-10-31)
Directions 1, 2 and 3 are implemented. See `docs/MONITOR_FUZZ_PCF.md`.
- Differences from the sketches above:
  - FUZZ granularity is P/16, not p/256, and only the flip kind exists.
  - The Direction 3 proposer is scripted, not an LLM.
  - No signed manifest is produced; `certificate.json` holds only results.
- Citations unchanged; verified in e144c66.
- 2026-10-31 22:50 CDT re-check: all 13 DOIs resolve on Crossref; titles, first-six authors and years match the table. No corrections needed. arXiv entries were last checked in e144c66.
