# Clock: 48 MHz design, 60 MHz demo board

The design is built and timed for 48 MHz (`info.yaml` `clock_hz`). The Jane Street FAQ says the Tiny Tapeout demo board's default project clock is 60 MHz (RP2350 at 120 MHz, divided by 2), measured +92 ppm on one board.

**Firmware protocols run at either clock.** All their timing comes from the host-set divider, so only the divider changes. The table below is computed from each firmware's tick count. It has **not been simulated at 60 MHz**; the protocol suite runs at 48 MHz.

| firmware | tick it needs | clkdiv at 48 MHz | clkdiv at 60 MHz | tick at 60 MHz |
|---|---|---|---|---|
| `uart_*.pe` (8 ticks per bit) | 1/(8 x baud) | clk/(8 x baud) - 1 | same formula; 115200 baud: 64 (+0.16 %) | |
| `ws2812.pe` | 125 ns | 5 | 6 | 116.7 ns: 0 = 350 ns high / 817 ns low, 1 = 700 / 467 ns, all inside the ±150 ns windows |
| `onewire.pe` | 1 µs | 47 | 59 | 1 µs exactly |
| `ps2_device*.pe` | 10 µs | 479 | 599 | 10 µs exactly |
| `swd.pe`, `jtag.pe` | any; 125 ns used | 5 | 7 | 133 ns (slightly slower SWCLK/TCK) |
| `can_tx.pe`, `can_rx.pe` (125 kbit/s) | 0.5 µs | 23 | 29 | 0.5 µs exactly |
| `eth_link.pe` | about 100 ns | 4 | 5 | 100 ns pulse; link pulses 15.4 ms apart; FLP clock-to-data 59.5 µs, clock-to-clock about 119 µs (802.3: 16 ± 8 ms, 62.5 ± 7 µs, 125 ± 14 µs) |

**USB needs exactly 48 MHz** (4 clocks per bit at full speed, 32 at low speed). At 60 MHz the USB block runs at the wrong bit rate and won't enumerate. To use USB, the clock pin has to get 48 MHz: either change the RP2350's clock setup or drive the clock pin from a dedicated oscillator, which the FAQ also suggests when accuracy matters. Neither has been tried on a board.

**Timing at 60 MHz** is an estimate, not a sign-off: the 8x4 layout has +6.41 ns setup slack at a 20.8 ns clock, so the worst path is about 14.4 ns, under the 16.7 ns period at 60 MHz. Static timing was not re-run at 16.7 ns.
