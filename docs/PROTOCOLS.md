# Protocols added as firmware after the RTL was frozen

**The point of this page:** ProtoEmu's RTL has not changed since 2026-11-02. Every protocol below
was added later, as a program for the same engine, with no change to the silicon. Each one is
checked the same way as the original three (UART, SPI, I2C):

1. **Firmware** in `firmware/*.pe`, assembled by `tools/peasm.py`.
2. **Simulation against an independent far-end model** (`test/test_protocols.py`). The model is a
   device written from its datasheet, not from the RTL. It checks every edge against the
   datasheet timing windows. The same tests run on the **RTL and on the gate-level netlist**
   (IHP sg13g2 cells).
3. **Firmware mutation testing** (`tools/fw_mutants.py`). Every instruction is mutated (delay ±1,
   SET value flipped, loop count ±1, bit order, open-drain toggle, branch forced, line deleted),
   and each mutant is run against the far-end model. Survivors are triaged, not hidden.
4. **Formal proof** where the timing claim is small enough. A SymbiYosys k-induction proof runs
   the firmware on the real `pe_core.v` with any host data and any FIFO timing.

Reproduce:
```
cd test && TESTMOD=test_protocols python run_cocotb.py                    # RTL
GATES=yes PDK=ihp-sg13g2 PDK_ROOT=... TESTMOD=test_protocols python run_cocotb.py   # gate level
cd ../formal && sby -f fw_ws2812.sby && sby -f fw_onewire.sby && sby -f fw_ps2.sby   # timing proofs
JOBS=4 python3 tools/fw_mutants.py firmware/ws2812.pe test_protocols WS2812_FW docs/fw_mutants_ws2812.md
```

## WS2812 / NeoPixel LED chains (`firmware/ws2812.pe`, 12 words)

| | |
|---|---|
| pins | P0 = DIN (push-pull) |
| clock | `clkdiv = 5` at 48 MHz, so 1 tick = 125 ns and 1 bit = 10 ticks = 1.25 µs (800 kbit/s) |
| host use | push bytes in wire order (G, R, B per LED, MSB first); stop pushing for ≥ 50 µs (≥ 280 µs for WS2812B-V5) to latch |
| measured | T0H **375 ns**, T1H **750 ns**, T0L **875 ns**, T1L **500 ns**; datasheet 400 / 800 / 850 / 450 ± 150 ns |

**How it works.** Each bit is `set pin 1 [2]` (3 ticks high), `out DIN msb [2]` (3 ticks of the data
bit), then 4 ticks low. The last bit of each byte is unrolled, so the `pull` and `set x` for the next
byte fit inside its low phase. The bit period is therefore exactly 10 ticks across byte boundaries
too, with no stretched low between bytes. When the host stops pushing, `pull` stalls with DIN low,
which is the reset/latch.

**Evidence**
| check | result |
|---|---|
| `test_ws2812_chain`: 8-LED chain model, 2 frames (incl. 0x00/0xFF extremes and random colours), 300 µs latch gap, strict datasheet window on **every** high and low pulse | **PASS RTL, PASS gate level** |
| `test_ws2812_idle_low_and_partial_refill`: DIN driven low while idle (no spurious pulse); a frame does not latch while bits are still going out and latches after a ≥ 50 µs gap | **PASS RTL, PASS gate level** |
| formal `fw_ws2812.sby` (k-induction, unbounded, any data, any FIFO underrun, any soft reset): W1 every high pulse is exactly 3 or 6 ticks; W2 inside a byte every bit period is exactly 10 ticks; W3 at a byte boundary ≥ 10; W4 only P0 driven, never halts | **PASS** (prove; cover reaches '0', '1' and a seamless byte boundary) |
| formal negative control: same harness, firmware with `out [3]` (one tick too long) | **FAILS as expected** (W1 counterexample: 7-tick high) |
| firmware mutation (`docs/fw_mutants_ws2812.md`) | **42/44 killed**. The 2 survivors are equivalent by inspection, not proven: deleting `set pin DIN 0` (the output register already resets to 0) and one extra tick of delay on `set oe DIN 1` before the first `pull` (start-up only; DIN is low either way) |

## 1-Wire master (`firmware/onewire.pe`, 28 words)

| | |
|---|---|
| pins | P7 = DQ (open drain, external 4.7 kΩ pull-up) |
| clock | `clkdiv = 47` at 48 MHz, so 1 tick = 1 µs |
| host use | push `N-1`, then N bytes. RX gets 1 presence byte (0x00 = device present, 0x80 = none, same as the I2C ACK byte), then one read-back byte per byte sent. To read, send 0xFF |
| measured | reset low **482 µs**, presence sampled 70 µs after release, next slot 491 µs after release; write-0 low **60 µs**, write-1 / read low **6 µs**, sample at 13 µs, slot 70 µs |

**How it works.** One 70 µs slot per bit does both write and read: drive low 6 µs, `out DQ od`
(releases the line for a 1, keeps it low for a 0), `in DQ` at 13 µs, release at 60 µs. Reset and
presence use the X loop counter for the 480 µs waits. Bytes are LSB first, because OUT and IN
shift right.

**Far-end model.** A DS18B20-style slave with READ ROM (0x33), MATCH ROM (0x55), SKIP ROM (0xCC),
WRITE SCRATCHPAD (0x4E) and READ SCRATCHPAD (0xBE). Its ROM and scratchpad carry the Maxim CRC-8.
The model holds a '0' read bit for only 15 µs, which is the worst case, so the master must sample
inside the datasheet window. It also checks the master's timing: reset low ≥ 480 µs, reset recovery
≥ 480 µs, write-1 low 1–15 µs, write-0 low 60–120 µs, and recovery ≥ 1 µs.

**Evidence**
| check | result |
|---|---|
| `test_onewire_read_rom_and_scratchpad`: READ ROM (CRC-8 checked); SKIP ROM + WRITE SCRATCHPAD (the slave stores the 3 bytes); READ SCRATCHPAD (9 bytes, CRC-8 checked); MATCH ROM with the right ROM (answers) and a wrong ROM (silent, reads 0xFF); 5 resets; zero timing-window errors | **PASS RTL, PASS gate level** |
| `test_onewire_no_device`: no slave, so presence = 0x80 and reads return 0xFF | **PASS RTL, PASS gate level** |
| firmware mutation (`docs/fw_mutants_onewire.md`) | **76/84 killed**. All 8 survivors only add 1 µs while the bus is released and idle (before the reset pulse, or between bytes or transactions), which 1-Wire doesn't bound, or delete a redundant start-up write. Argued equivalent, not proven |
| `test_onewire_sample_points`: pins the master's sample instants with a slave at the edge of them. A read-0 held 14 µs reads as 0 and one held 12 µs reads as 1 (sample at 13 µs). A presence pulse ending 71 µs after release is seen and one ending at 69 µs is not (sample at 70 µs) | **PASS RTL, PASS gate level** |
| documented timing, exact to the tick: reset 482 µs, first slot 491 µs after release, 6 / 60 µs slot lows, 70 µs slots inside a byte | asserted in `test_onewire_read_rom_and_scratchpad`, **PASS** |
| formal `fw_onewire.sby` (k-induction, unbounded, any byte count and data, any slave answer on DQ, any TX timing, any soft reset; RX FIFO assumed never full, since a PUSH stall only lengthens a release): O1 DQ only pulled low, only P7 driven; O2 every master low is exactly 6, 60 or 482 ticks; O3 release ≥ 480 ticks after a reset pulse; O4 release ≥ 10 ticks after a slot; O5 never halts | **PASS** (4,717-state generated invariant). No cover task: the first slot is about 1,000 clocks deep. All three pulse kinds are covered in simulation |
| formal negative control: one slot `nop [14]` → `[13]` (write-0 low 59 µs), invariant regenerated as the plain reachable set (`FWINV_NOCHECK=1`) | **FAILS as expected** on O2 |

## PS/2 device → host (`firmware/ps2_device.pe`, 35 words)

| | |
|---|---|
| pins | P6 = CLK, P7 = DATA, both open drain (the PS/2 host provides the pull-ups) |
| clock | `clkdiv = 479` at 48 MHz, so 1 tick = 10 µs |
| host use | push one byte per frame (for example keyboard scancodes). The engine adds start, odd parity and stop, and drives the clock |
| measured | CLK **12.5 kHz**, **40 µs high / 40 µs low** (spec 10–16.7 kHz, 30–50 µs per phase); DATA changes 20 µs after CLK rises and 20 µs before it falls (spec ≥ 5 µs) |

**How it works.** The ISA has no XOR, so odd parity lives in the program counter, as in
`uart_tx_8e1.pe`. There are two copies of the bit loop ("even so far" and "odd so far"), and each bit
reads DATA back (`in DATA`) and branches on it. Before each frame the engine executes `wait 1 CLK`,
so a host holding CLK low (inhibit) holds the frame back.

**Evidence**
| check | result |
|---|---|
| `test_ps2_device_scancodes`: PS/2 host model; 16 frames (make/break 'A', the extended E0 right-arrow sequence, 0x00, 0xFF, random); framing, odd parity, CLK phase windows and DATA-change rules on every bit; phases exactly 40/40 µs | **PASS RTL, PASS gate level** |
| `test_ps2_device_host_inhibit`: the host holds CLK low for 1 ms with a byte queued. DATA is never touched, and after release the byte arrives intact | **PASS RTL, PASS gate level** |
| formal `fw_ps2.sby` (k-induction, unbounded, any byte, any FIFO timing, any soft reset; host does not inhibit): P1 start 0, odd parity, stop 1; P2 every CLK phase in a frame is exactly 4 ticks; P3 DATA changes only mid-CLK-high; P4 open drain only, P6/P7 only, never halts | **PASS** (prove; cover reaches a complete frame and both parity values) |
| formal negative control: parity path mutated (`set oe DATA 0` → `1` in the even-parity branch), invariant regenerated as the plain reachable set | **FAILS as expected** on the P1 odd-parity assertion |
| firmware mutation (`docs/fw_mutants_ps2_device.md`) | **104/117 killed**. 13 survivors remain and have not been triaged or proved equivalent. The run was taken just before the host model also checked the CLK low after the stop bit |
| not covered | host → device commands (for example LED set and reset). Real devices also check for inhibit before every bit; this firmware checks only before each frame |

## Why these three

- **WS2812** has no clock line, and the bit value is encoded in pulse *width* at a 125 ns
  resolution. That tests the engine's cycle-exact timing, which a UART-style block can't do.
- **1-Wire** uses a single open-drain line for both directions, with time-slot signalling, a reset
  and presence handshake, and a slave that answers inside the master's slot. That tests
  open-drain OUT, IN sampling and long counted delays together.
- **PS/2** flips the usual roles: the chip is the *device* and drives the clock, with
  open-drain lines, odd parity computed with no XOR instruction, and a host that can inhibit.

None of the three was a design target when the ISA was frozen. All fit in the 64-word program
memory.

## Next candidates and what the ISA allows (assessed 2026-11-20)

| protocol | fits the current ISA? | notes |
|---|---|---|
| PS/2 host → device commands, PS/2 host role | yes | done for device → host (above). Next: host → device (the device clocks while the host drives DATA) |
| SWD | yes, with host help | turnaround and the 3-bit ACK fit; the 32-bit data parity is cheapest to compute on the host; 8-bit OSR means 4 pulls per word |
| JTAG | yes, at half rate | TMS and TDI are both per-bit data streams, but there is only one OSR. The host packs TMS/TDI pairs into each byte and the firmware does `out TDI`, `out TMS` per TCK |
| CAN | partly | bit timing and arbitration readback work. Bit stuffing and CRC-15 would have to be precomputed by the host. Detecting lost arbitration needs "pin ≠ last OUT bit" as a JMP condition. **Smallest ISA change:** add JMP cond "IN pin != last OUT bit" (replaces one of the 8 conditions, or uses a spare MISC slot) |
