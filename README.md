# ProtoEmu: a programmable protocol-emulator ASIC (Tiny Tapeout IHP, 6x4)

This is an entry for the Jane Street protocol-emulator ASIC competition (https://blog.janestreet.com/protocol-emulator-asic-competition/). It targets Tiny Tapeout on IHP 130 nm, 6x4 tiles, with a deadline of 18 Jan 2027. It is licensed Apache-2.0.

ProtoEmu is a small PIO-style bit-bang engine. Protocols are **firmware**, not fixed hardware: the same silicon runs UART TX and RX, an SPI master, and an I2C master write with clock stretching.

- Chip-level documentation, ISA, host protocol and pinout: `docs/info.md`.
- Tiny Tapeout metadata: `info.yaml`.

## Layout of the repo
- `src/project.v`: top module `tt_um_hvenkatesh_protoemu`. It contains the host SPI slave, the command decoder, synchronizers and the pin mapping.
- `src/pe_core.v`: the engine (32×16 instruction memory, X/Y/OSR/ISR/LB/FLAG). `src/pe_fifo.v` holds the 4-deep FIFOs.
- `tools/peasm.py`: the assembler.
- `firmware/*.pe`: `uart_tx`, `uart_rx`, `spi_master`, `i2c_master_write`.
- `ref/`: the fixed-function UART from the first proof of concept, used as a reference model, with its Verilog testbench.

## Verification
Requirements are cocotb 2.x and Icarus Verilog. Run the suite with:

`cd test && python run_cocotb.py`

The cocotb testbench is in `test/test.py`. It assembles the real firmware and loads it through the host SPI port, exactly as a user would. It checks the pins against independent Python protocol models: a UART decoder and driver, an SPI slave, and an I2C slave on a wired-AND bus with pull-ups. Result: **11/11 tests pass**.

| test | what it checks |
|---|---|
| reset_and_status | reset values, status byte |
| isa_loop_counts | JMP conditions, X/Y loop counts, delays, HALT |
| assembler_rejects_bad_input | assembler error paths, 32-word limit |
| uart_tx / uart_tx_slow_baud | 16 back-to-back bytes; two baud rates |
| uart_rx | byte reception, framing error sets FLAG, recovery |
| uart_rx_baud_tolerance | ±3 % baud mismatch |
| spi_master | 6 bytes full-duplex, mode 0, CS framing |
| i2c_write_ack_nack | start/stop, address+data, ACK and NACK (wrong address) |
| i2c_clock_stretch | slave holds SCL low; master waits |
| soft_reset_mid_frame | soft reset aborts a transfer cleanly |

Other checks:
- **Reference UART:** `./run_tests.sh` runs 341 self-checks with 0 errors across 4 parameter sets.
- **Lint:** Verilator `-Wall` is clean.
- **Synthesis:** Yosys mapped to the IHP sg13g2 typical liberty gives 2,765 cells, 776 flip-flops and about 63.5k µm². That is a small fraction of 6x4.

**Not yet verified:**
- GDS hardening, DRC/LVS and timing (needs the Tiny Tapeout GitHub Action)
- gate-level simulation
- formal properties

## LLM-assisted design and the NumGate angle
This design was developed with an LLM assistant. Following the NumGate idea (do not trust model output; gate it with independent checks), nothing generated was accepted without a machine check.

Every claim in this README is backed by a test or tool log. The testbench uses protocol models written independently of the RTL. Several real bugs were caught this way rather than by review:
- the MISO response timing
- FIFO overflow dropping bytes
- a stale FLAG causing false UART framing errors
- a test-harness race on the open-drain bus

## Roadmap
See `PLAN.md`. Next steps:
- I2C read firmware
- SPI modes 1–3
- a 64-word program memory or a second engine (area allows it)
- a low-speed USB feasibility study

USB and Ethernet are **not** implemented.
