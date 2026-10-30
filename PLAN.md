# Milestones to 18 Jan 2027 (rough, weekly)
| Week of | Milestone |
|---|---|
| Oct 26 | ✅ Toolchain, UART tx/rx + testbench, repo |
| Nov 2 | Clone Tiny Tapeout IHP Verilog template (ttihp-verilog-template); set `tiles: "6x4"`; wrap UART in `tt_um_*`; run GDS GitHub Action early |
| Nov 9 | Architecture spec for the programmable engine: tiny ISA (set/read pin, wait cycles, wait-pin, shift in/out, jump/loop), FIFOs, instruction memory (flops vs SRAM), host load interface |
| Nov 16 | Implement core v0 + assembler (Python); UART TX/RX as firmware, differential test vs. fixed UART models |
| Nov 23 | SPI (modes 0–3) firmware + SPI reference model and tests (cocotb random tests) |
| Nov 30 | I2C master (open-drain on uio pins, clock stretching, ACK/NACK) firmware + tests |
| Dec 7 | Synthesis/area check on IHP in CI, timing at target clock; formal properties (SymbiYosys); coverage reports |
| Dec 14 | Stretch: low-speed USB (1.5 Mbit, NRZI, bit stuffing) feasibility |
| Dec 21 | Stretch: 10BASE-T (Manchester) or JTAG/SWD as fallback stretch; holiday buffer |
| Dec 28 | Feature freeze; FPGA test if a board is available |
| Jan 4 | Tiny Tapeout wrapper final pinout, `info.yaml` docs, GDS green, precheck, gate-level sim |
| Jan 11 | Docs/writeup, demo firmware, final GDS; submit before Jan 18 via Jane Street's final form |

## Status 2026-10-29
- ✅ Template integration: tiles 6x4, info.yaml and pinout, docs/info.md.
- ✅ Core v0: ISA, assembler, and firmware for UART TX/RX, SPI master and I2C write.
- ✅ Tests: 11/11 cocotb tests pass, and the reference UART passes 341 checks.
- ✅ Yosys synth on IHP sg13g2 typ lib: 2,765 cells, 776 FFs, about 63.5k µm². That is about 9–15% of a 6x4 area, so there is room for 64-word program memory, a second engine, or USB helpers.
- ⏳ GDS/precheck: needs the GitHub Action, which runs after her OK to push. Local OpenROAD was not installable on the box (no root; conda packages are stale).
- ⏳ Next:
  - I2C read firmware
  - SPI modes 1–3 tests
  - timing at 50 MHz from the GDS run
  - gate-level sim
  - SymbiYosys properties
  - USB low-speed feasibility (Dec 14)
