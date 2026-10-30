## How it works

ProtoEmu is a small programmable bit-bang engine, similar in spirit to the RP2040 PIO. It runs a 32-word program of 16-bit instructions. Those programs implement UART, SPI and I2C on the 8 `uio` pins.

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
| 6 | NOP | |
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
| `0x05` | (dummy) | status `{flag,halted,run,tx_full,tx_empty,rx_full,rx_empty,0}` |

## How to test

1. Drive ui[2:0] from a microcontroller (for example the RP2040 on the TT demo board) as an SPI master.
2. Load a program from `firmware/`, set `clkdiv`, then write `0x02 0x01` to start it.
3. Choose the firmware:
   - **UART:** `uart_tx.pe` uses one tick per 1/8 bit; set `clkdiv = clk/(8*baud) - 1`.
   - **SPI master:** `spi_master.pe` uses P2–P5.
   - **I2C write:** `i2c_master_write.pe` uses P6/P7. It needs external pull-ups.

## External hardware
- A host microcontroller (the TT demo board RP2040).
- For I2C, 4.7k pull-ups on uio[6] and uio[7].
