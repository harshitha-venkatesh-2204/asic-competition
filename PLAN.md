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
