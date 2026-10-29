# Protocol Emulator ASIC — UART proof of concept

Starting point for an entry to the Jane Street protocol emulator ASIC competition
(https://blog.janestreet.com/protocol-emulator-asic-competition/): Tiny Tapeout, IHP SG13G2 130nm,
6x4 tiles, deadline 18 Jan 2027. This repo is open source (Apache-2.0) from day one.

Status: **fixed-function UART only**. The competition asks for a *programmable* bit-bang engine
(PIO/PRU-like); this UART is the reference model and the first protocol the programmable core must reproduce.

## Design
- `src/uart_tx.v` — 8N1 transmitter. Params `CLK_HZ`, `BAUD`; divider `DIV = CLK_HZ/BAUD`.
  valid/ready handshake; 10-bit shift frame; line idles high; async active-low reset.
- `src/uart_rx.v` — 8N1 receiver. 2-flop synchronizer, start bit re-checked at mid-bit (glitch
  rejection), data sampled at mid-bit, `valid` pulse on good stop bit, `frame_err` pulse on low stop bit.
- Generic Yosys synthesis (not IHP-mapped): uart_tx 107 cells, uart_rx 157 cells at DIV=434.
  These are generic gate counts, not IHP area numbers.

## Verification
Run `./run_tests.sh` (or `make lint test`). Tools: Icarus Verilog, Verilator lint, Yosys (oss-cad-suite 2026-10-29).
`test/tb_uart.v` is a self-checking Verilog testbench; it runs at 4 parameter sets
(CLK_HZ/BAUD = 1M/62.5k, 50M/115200, 12M/9600, 1M/250k → DIV 16, 434, 1250, 4).

| Test | What it checks |
|---|---|
| T1 reset | tx idles high in reset, ready after release |
| T2 transmit | tx line sampled independently mid-bit: start, 8 data LSB-first, stop (0xA5) |
| T3 back-to-back | 64 random bytes, tx→rx loopback, sent with no idle gap, each byte compared + count |
| T4 receive | all 256 byte values from a bit-banged driver (independent of uart_tx) |
| T5 framing error | stop bit low → `frame_err`, no `valid`; next good frame received |
| T6 glitch | 1/4-bit low pulse on idle line is not taken as a start bit |
| T7 reset mid-frame | reset during a frame returns both to idle, no spurious bytes, works afterwards |

Result (see `sim_results.txt`): 341 checks, 0 errors, at all 4 parameter sets. Verilator `-Wall` lint clean.

**Coverage**: no code-coverage tool has been run yet; the claim is only *feature* coverage per the table.
Not covered yet: baud-rate mismatch tolerance (±2–3% clock skew), break condition, parity/2 stop bits,
formal proofs. Next step: Verilator `--coverage` line/toggle metrics, SymbiYosys properties, cocotb random tests.

## Where LLM-assisted generation fits, and how its output gets checked
LLMs are useful for boilerplate (testbench tasks, protocol driver models, the Tiny Tapeout wrapper,
`info.yaml`/docs) and for drafting firmware for the programmable core. Following the NumGate idea
(don't trust generated output without an independent check), nothing generated is accepted on its own word:
- RTL is checked by a testbench whose reference model is written independently of the RTL (e.g. T4 drives
  the receiver with a bit-banged model, not with `uart_tx`; T2 samples the line directly).
- Lint (`verilator -Wall`) and synthesis must be clean; simulation numbers in this README come from logs, not prose.
- Planned: formal properties (SymbiYosys) for invariants like "tx is high whenever ready", and
  differential testing of programmable-core firmware against these fixed-function UART/SPI/I2C models.
