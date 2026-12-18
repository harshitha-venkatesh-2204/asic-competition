<!---
This file is used to generate the Tiny Tapeout project datasheet.
-->

## How it works

ProtoEmu is a small programmable bit-bang engine, similar in spirit to the RP2040 PIO. A protocol is a program, not a block of logic: load a different program over SPI and the same silicon speaks a different protocol. It has two engines, and each runs a program of up to 128 16-bit instructions (two 64-word pages). Those programs implement UART, SPI, I2C, WS2812, 1-Wire, PS/2 (device side, both directions), an ARM SWD debug probe, a JTAG probe and a CAN 2.0A transmitter and listen-only receiver on the 8 `uio` pins. Everything after UART, SPI and I2C was written after the hardware was frozen. A separate hardware USB 1.1 device (low or full speed) can take over uio[0..2].

- **Timing:** each instruction takes one *tick*, plus an optional 0–15 tick delay. One tick is `clkdiv+1` system clocks.
- **Registers:**
  - X and Y loop counters
  - an 8-bit OSR (output shift) and ISR (input shift)
  - LB (the last sampled bit)
  - a sticky FLAG for errors and NACKs
- **FIFOs:** a 4-deep TX FIFO and a 4-deep RX FIFO connect the engine to the host.

### ISA (`[15:13]` op, `[12:9]` delay, `[8:0]` arg)
| op | name | arg |
|---|---|---|
| 0 | JMP | `[8:6]` cond (always, X==0, X--!=0, Y==0, Y--!=0, LB==1, TXempty, TXnotempty), `[5:0]` addr |
| 1 | WAIT | `[8]` level, `[2:0]` pin |
| 2 | IN | `[3]` msb-first, `[2:0]` pin (also sets LB) |
| 3 | OUT | `[4]` open-drain, `[3]` msb-first, `[2:0]` pin |
| 4 | SET | `[8:7]` 0=pin out, 1=pin oe, 2=X, 3=Y; value `[6:0]`/`[3]`; pin `[2:0]` |
| 5 | MISC | PULL, PUSH, FLAG, NOP, X<=OSR, Y<=OSR, ISR<=0, OSR<=ISR |
| 6 | CHECK | `nop` (all zero); `expect`/`tst` (sample a pin into LB, raise a violation code if it is not the expected level; `tst` never raises one); `within` (wait for a level for at most Y ticks); `viol` (raise a violation); `fuzz` (fault injection, see below) |
| 7 | HALT | |

The assembler `tools/peasm.py` translates `firmware/*.pe` into these instructions.

### Host interface (SPI mode 0 slave on ui[2:0], SCK <= clk/8)
| command | bytes | meaning |
|---|---|---|
| `0x80\|a` | hi, lo | write instruction word `a` |
| `0x01` | hi, lo | clock divider |
| `0x02` | c | bit0 run, bit1 soft reset, bit2 clear FLAG |
| `0x03` | data... | push to TX FIFO |
| `0x04` | (dummy) | pop RX FIFO byte (returned on MISO) |
| `0x05` | (dummy) | status `{flag,halted,run,tx_full,tx_empty,rx_full,rx_empty,wdt}` |
| `0x40\|a` | (dummy x2) | read back instruction word `a` (hi, lo) |
| `0x06` | (dummy) | USB `{configured, address[6:0]}` |
| `0x07` | (dummy) | USB last bRequest |
| `0x08` | (dummy) | USB good-packet counter (mod 256) |
| `0x0F` | e | engine select: e[0]=1 points `0x80\|a`, `0x40\|a`, `0x01`, `0x02` (bits 0-2), `0x03`, `0x04`, `0x05` at engine 1 (reset 0 = engine 0) |
| `0x10` | m | pin owner mask: bit i=1 gives uio[i] to engine 1 (reset 0). Both engines read every pin |
| `0x11` | p | load page: p[0] is address bit 6 for `0x80\|a` and `0x40\|a`, so they reach words 64..127 of the selected engine (reset 0 = words 0..63; a host that never sends `0x11` sees the old 64-word map) |
| `0x09` | w | watchdog: if the core sits on the same stalled `wait` for (w+1)×256 clocks, it is soft-reset and status bit0 (WDT) is set. The bit stays set until cleared with control bit2 (`0x02 0x04`). w=0 disables (default) |

### USB device (ui[3]=1)
- uio[0]=D+, uio[1]=D-, uio[2] drives a 1.5k pull-up (to D+ at full speed, D- at low speed; ui[4]=1 selects low speed).
- Clock must be 48 MHz for full speed; low speed works at 48 MHz too (32 clocks/bit).
- Endpoint 0 only: GET_DESCRIPTOR (device, configuration), SET_ADDRESS, SET_CONFIGURATION; others STALL. VID:PID 1209:0001 (pid.codes test).
- Add 22 ohm series resistors on D+/D-. TT pads are not USB-compliant transceivers; low speed is the realistic target.

## How to test

The dividers below are for a 48 MHz clock. The demo board's default is 60 MHz: see `docs/CLOCK.md` for the 60 MHz dividers and for USB, which needs exactly 48 MHz.

1. Drive ui[2:0] from a microcontroller (for example the RP2040 on the TT demo board) as an SPI master.
2. Load a program from `firmware/`, set `clkdiv`, then write `0x02 0x01` to start it. Program memory has no reset, so also write HALT (`0xE000`) to every unused word (a mutation run on 2026-11-20 showed why: a program that runs off its end would execute whatever the memory powered up with).
3. Choose the firmware:
   - **UART:** `uart_tx.pe` uses one tick per 1/8 bit; set `clkdiv = clk/(8*baud) - 1`.
   - **SPI master:** `spi_master.pe` uses P2–P5.
   - **I2C:** `i2c_master_write.pe` / `i2c_master.pe` (write + repeated-start read) use P6/P7. They need external pull-ups.
   - **WS2812 / NeoPixel:** `ws2812.pe` drives DIN on P0. Set `clkdiv = 5` at 48 MHz (125 ns tick), then push G, R, B bytes per LED. Stop pushing for at least 280 µs to latch. Add a 3.3 V→5 V level shifter if the LEDs run at 5 V.
   - **1-Wire master:** `onewire.pe` uses P7 (open drain, 4.7k pull-up). Set `clkdiv = 47` at 48 MHz (1 µs tick), then push N-1 and N bytes (send 0xFF to read). RX returns the presence byte (0x00 present, 0x80 none), then one byte per byte sent.
   - **PS/2 device (keyboard/mouse side):** `ps2_device.pe`, with CLK on P6 and DATA on P7 (open drain; the PS/2 host has the pull-ups). Set `clkdiv = 479` at 48 MHz (10 µs tick) and push one byte per frame. CLK runs at 12.5 kHz. Use a level shifter for 5 V PS/2 hosts.
   - **ARM SWD probe:** `swd.pe`, with SWCLK on P0 and SWDIO on P1. Set `clkdiv = 5` at 48 MHz (SWCLK 1.6 MHz). Push `0x00, N-1, bytes` for raw bit sequences (line reset, JTAG-to-SWD `0x9E 0xE7`), or a request byte: pop the ACK (`0x20` OK), then push `1` (read: pop 4 data bytes + parity byte), `2` (write: push 4 data bytes + parity byte) or `0` (no data phase). See `docs/PROTOCOLS.md`.
   - **JTAG probe:** `jtag.pe`, with TCK on P0, TMS on P1, TDI on P2 and TDO on P3. Set `clkdiv = 5` (TCK 1.14 MHz). Push one byte per 4 TCK cycles (bit 2i = TDI, bit 2i+1 = TMS); pop one byte back per byte, TDO in bits 4..7.
   - **CAN 2.0A (125 kbit/s):** `can_tx.pe` (TXD on P0, RXD on P1) or `can_rx.pe` (listen-only, RXD on P1, never drives a pin). Set `clkdiv = 23` at 48 MHz (0.5 µs tick, 16 ticks per bit, sampled at 75 %). The host does the bit stuffing and the CRC-15. TX: push N-1, then N bytes of the stuffed frame from SOF through the CRC delimiter, padded in front with 1s; pop one readback byte per byte sent, then one byte whose bit 7 is the ACK slot (0 = acknowledged). FLAG set means arbitration was lost; the readback is then the winner's frame. The engine halts after each frame; soft-reset it before the next. RX: pop raw bus bits continuously, one byte per 8 bits. Needs a CAN transceiver on a Pmod. The node can't acknowledge other nodes' frames or send error frames (not implemented). Details: `docs/WALKTHROUGH_CAN.md`.
4. USB: set ui[3]=1 (and ui[4]=1 for low speed), wire D+/D-/pull-up to a USB connector, plug into a PC: it should enumerate as 1209:0001. Read command 0x06 to see the assigned address.
5. A MicroPython demo is in `demo/tt_demo.py`. It runs in simulation; it has not run on hardware, because no chip exists yet.

## External hardware
- A host microcontroller (the TT demo board RP2040).
- For I2C, 4.7k pull-ups on uio[6] and uio[7].
- For 1-Wire, a 4.7k pull-up on uio[7]. For PS/2 and 5 V WS2812 strips, a level shifter.
- For CAN, a 3.3 V CAN transceiver (TXD on uio[0], RXD on uio[1]) and **a 10 kΩ pull-up to 3.3 V on TXD** (assumption, not checked on a board). The firmware drives TXD push-pull and does not need it. It keeps the bus recessive while the pin is not driven: before the engine starts, in reset and in monitor mode, when the chip's output enable is off. Some transceivers have an internal TXD pull-up; check the datasheet of the part you buy.
- For USB: a USB connector, 22 ohm series resistors on D+/D-, 1.5k resistor from uio[2] to D+ (FS) or D- (LS).

## Monitor and fuzz modes
- **Monitor mode:** set ctrl bit 3 (host command 0x02). The chip then drives no pins and runs a checker program, for example `chk_uart.pe`, `chk_i2c.pe` or `chk_spi_modeN.pe`.
- **Violation readout:** read the first violation with command 0x0A (valid and code, PC), 0x0B (timestamp) and 0x0C (count). Clear it with ctrl bit 2.
- **Fuzzing:** the `fuzz P` instruction flips OUT bits with probability P/16. The seed is set with command 0x0E (then a soft reset), and the number of injected faults is read with command 0x0D.
