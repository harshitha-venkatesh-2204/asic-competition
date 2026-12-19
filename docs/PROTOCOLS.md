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
COCOTB_TEST_FILTER=test_can TESTMOD=test_protocols python run_cocotb.py      # CAN only
cd ../formal && sby -f fw_ws2812.sby && sby -f fw_onewire.sby && sby -f fw_ps2.sby && sby -f fw_ps2_device_bidir.sby && sby -f fw_swd.sby && sby -f fw_jtag.sby && sby -f fw_can_tx.sby prove && sby -f fw_can_rx.sby prove   # proofs
formal/negctl.sh swd swd "s.replace('        jmp trn               # X = 0', '        jmp top')"   # SWD negative control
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
| firmware mutation (`docs/fw_mutants_ps2_device.md`) | **106/117 killed** in the recorded run (earlier docs said 104/117 by mistake), **107/117** after the HALT-fill test-bench fix. The 10 other survivors are triaged as equivalent, argued and not proven: start-up writes, extra idle time, and the start bit set 10 µs earlier or later, still ≥ 5 µs before CLK falls. The run was taken just before the host model also checked the CLK low after the stop bit |
| not covered | host → device commands: done in `ps2_device_bidir.pe` (next section). Real devices also check for inhibit before every bit; this firmware checks only before each frame. With the 128-word memory (PR #67, merged 17 December), `ps2_device_pb.pe` adds the per-bit check for device -> host frames (simulation on the RTL and at gate level, docs/IMEM_CRC.md) |

## PS/2 device, both directions (`firmware/ps2_device_bidir.pe`, 59 words)

| | |
|---|---|
| pins | P6 = CLK, P7 = DATA, both open drain (as `ps2_device.pe`) |
| clock | `clkdiv = 479` at 48 MHz, so 1 tick = 10 µs |
| host use | push a byte to send it (device → host, as `ps2_device.pe`). Every command the PS/2 host sends arrives as **2 bytes** in the RX FIFO: the data byte, then a status byte (bit 7 = stop bit, bit 6 = parity bit, as sampled). The host MCU checks odd parity and answers 0xFE (resend) on an error, as a keyboard does |
| measured | both directions: CLK **40 µs high / 40 µs low** on every clock (spec 30–50 µs); host → device: DATA sampled 20 µs after each CLK rise; ACK driven 30 µs after the 10th rise, 10 µs before the 11th fall |

**How it works.** Before every frame the engine waits for CLK to be released (`wait 1 CLK`), then reads DATA.
DATA low with CLK released is the host's *request-to-send*, which takes priority over a queued byte. For a
host → device frame the engine generates 11 clocks, samples DATA 20 µs after each rising edge (the host changes
DATA while CLK is low), pushes the data byte, samples parity and stop, then drives DATA low (ACK) through the 11th
clock and releases both lines. The device → host path is the same parity-in-the-program-counter code as
`ps2_device.pe`. The ISA has no XOR, so the received parity is reported, not checked, on chip.

**Evidence**
| check | result |
|---|---|
| `test_ps2_host_to_device_commands`: a PS/2 host *sender* model written from the PS/2 protocol description (inhibit ≥ 100 µs, request-to-send, data set while CLK is low). Commands 0xFF reset, 0xED 0x07 set LEDs, 0xF0 0x02, 0xEE echo, 0x00 and 4 random bytes, plus one with a **wrong parity bit** and one with a **wrong stop bit**. Half the commands hold DATA low for 100 µs before CLK is released (the protocol does not bound this gap), so the device must wait for CLK high, not just DATA low. Each command is ACKed; the host MCU gets the byte and the sampled parity/stop; the bad-parity and bad-stop commands are reported as such. CLK phases exactly 40/40 µs; the device never drives DATA before the stop bit; lines released after the ACK | **PASS RTL, PASS gate level** |
| `test_ps2_bidir_command_then_reply`: a keyboard conversation. Host sends 0xFF, the MCU answers 0xFA 0xAA device → host; then 0xED 0x02, each answered 0xFA | **PASS RTL, PASS gate level** |
| `test_ps2_bidir_device_to_host`, `test_ps2_bidir_host_inhibit`: the full device → host scancode and inhibit tests of `ps2_device.pe`, run on this firmware (odd and even parity, strict timing) | **PASS RTL, PASS gate level** |
| formal `fw_ps2_device_bidir.sby` (k-induction, unbounded, any byte, any FIFO timing, any soft reset, **any host DATA behaviour** outside device → host frames; host does not inhibit CLK; RX FIFO never full): B1 device → host frames are start 0, odd parity, stop 1; B2 **every** CLK high and low phase in a frame, both directions, is exactly 4 ticks; B3 DATA changes only while CLK is high (device → host bits ≥ 2 ticks before the fall, the ACK ≥ 1 tick = 10 µs, spec ≥ 5 µs); B4 in a host → device frame the device never drives DATA during clocks 1–10, drives the ACK at the 11th falling edge and holds it through the 11th low phase; B5 open drain, P6/P7 only, never halts | **PASS** (prove, 666-state generated invariant; cover reaches a complete device → host frame, a complete host → device frame with ACK, and the end of a host → device frame) |
| formal negative controls (`formal/negctl.sh ps2_device_bidir ps2b ...`): ACK instruction replaced by `nop`; even-parity branch `set oe DATA 0` → `1` | both **FAIL as expected** (B4 ACK assertion; B1 odd-parity assertion) |
| firmware mutation (`docs/fw_mutants_ps2_bidir.md`, survivor rerun `docs/fw_mutants_ps2_bidir_rerun.md`) | **171/197 killed** in the first run (finished 2026-11-23 01:23 CST, `logs/fw_mutants_ps2_bidir.log`). Two survivors were real test gaps, so the host model was strengthened and the 26 survivors were run again (`RERUN_SURVIVORS`, `logs/fw_mutants_ps2_bidir_rerun.log`): **173/197 killed**. The gaps were deleting the first `wait 1 CLK`, so the device clocked while the host still held CLK low (killed now that half the commands hold DATA low for 100 µs before CLK is released), and sampling the stop bit from the wrong pin (killed by a new stop-bit framing-error command). Of the 24 that are left, **22 are argued equivalent, none proven**: 4 delete or delay start-up writes to registers that are already 0 after reset; 14 add one 10 µs tick while the bus is idle or before the first clock of a frame, and PS/2 allows the device up to 15 ms; 4 move the start-bit setup (10 or 30 µs, spec ≥ 5 µs) or the DATA release after the ACK by one tick. **2 are not equivalent**: deleting the second `wait 1 CLK` (just before the start bit), or retargeting it to DATA, removes the inhibit recheck. A host that inhibits in that 3-tick window would be missed. No test hits a window that narrow. **Since 2026-11-24 the inhibit proof below kills both** |
| formal `fw_ps2_device_bidir_inhibit.sby` (2026-11-24; same scope, plus a host that may **inhibit CLK at any tick, for any length, outside frames**; details and traces in [`ps2_inhibit_formal.md`](ps2_inhibit_formal.md)) | `prove` **PASS** (unbounded, 1410-state invariant): B0–B5 still hold; I2 the device clocks a device → host frame into an inhibit only if it began ≤ 3 ticks before that first falling edge (age ≤ 4 ticks); I3 ≤ 5 ticks for a host → device frame after a request-to-send; I4 the start bit appears under an inhibit only if it is ≤ 2 ticks old. `cover`: all 5 reached (the bounds are tight). `cex_tx` / `cex_rx` (`expect fail`): "never clocks into an inhibit that began on an earlier tick" **FAILS as expected**, counterexamples at step 12 / step 9: the documented gap, now characterized exactly |
| inhibit negative controls (`negctl.sh ps2_device_bidir ps2bi <mutation> ps2_device_bidir_inhibit`): the 2 real-gap survivors (2nd `wait 1 CLK` deleted; retargeted to DATA) and that wait replaced by `nop` | all 3 **FAIL as expected** (I4) |
| not covered | the sample point of host → device bits is checked in simulation only (the proof sees what the engine drives, not when it samples). Host inhibit *during* a frame (an abort) is not handled: real devices check for inhibit before every bit; this firmware checks before each frame. An inhibit that starts 1–3 ticks (10–30 µs) before a device → host frame's first falling edge, or 1–5 ticks before a host → device frame's, is missed (proved bound + counterexample above); the byte is then lost, not resent |

## ARM SWD probe (`firmware/swd.pe`, 54 words)

| | |
|---|---|
| pins | P0 = SWCLK (push-pull), P1 = SWDIO (push-pull while the probe drives it, released for the target; the target side has the usual pull-up) |
| clock | `clkdiv = 5` at 48 MHz, so 1 tick = 125 ns; one bit = 5 ticks (SWCLK low 2, high 3) = **1.6 MHz** |
| host use | raw bits: push `0x00, N-1`, then N bytes (LSB first): line reset `7 x 0xFF`, JTAG-to-SWD `0x9E 0xE7`, idle `0x00`. Transfer: push the 8-bit request; pop the ACK byte (`0x20` OK, `0x40` WAIT, `0x80` FAULT, `0xE0` no answer); push one control byte: `0` no data phase, `1` read (pop 4 data bytes LSB first + 1 byte with the parity in bit 7), `2` write (push 4 data bytes + 1 byte with the parity in bit 0; its 7 zero bits are idle cycles) |
| measured | SWCLK low **250 ns** on every bit, high ≥ 375 ns; 625 ns bit period inside a byte; SWCLK stretches high (stops) at byte and phase boundaries and while the host decides after the ACK |

**How it works.** The request, the raw bit sequences and the write data all use the same 4-instruction bit loop
(`set pin SWCLK 0`, `out SWDIO`, `set pin SWCLK 1 [1]`, `jmp x--`). The probe changes SWDIO only while SWCLK is low;
the target samples on the rising edge. For the turnaround the probe releases SWDIO (`set oe SWDIO 0`) while SWCLK is
low, then reads the 3 ACK bits with `in` one tick after each falling edge. The read loop is the same with `in`
instead of `out`. The request byte is never 0 (its start bit is 1), so `movx` + `jmp !x` tells a request from a raw
header. The ISA has no compare instruction, so the firmware does not decode the ACK itself. It pushes the ACK and
waits for one control byte from the host, which decodes `0`, `1` and `2` with `jmp !x` and one `jmp x--`. That
puts the ACK policy (retry on WAIT, ABORT on FAULT, line reset after a protocol error) in host software, where
CMSIS-DAP also keeps it. SWD is synchronous, so stopping SWCLK while the host decides is allowed.

**Far-end model.** An ARM SW-DP + MEM-AP target written from ADIv5.2 (IHI 0031), not from the firmware: line reset
(≥ 50 ones), JTAG-to-SWD select (0xE79E between line resets), "first access after a line reset must be a DPIDR read",
request parity/stop/park checks (a bad request makes the target go silent until the next line reset), DPIDR
0x2BA01477, CTRL/STAT with power-up request→ack, SELECT, RDBUFF, ABORT, a MEM-AP (CSW, TAR with auto-increment,
DRW, IDR 0x24770011) with **posted reads**, WAIT injection, STICKYERR on a bus error or an AP access before power-up,
and WDATAERR on a write with bad data parity (the write is dropped). On every clock it also checks: no contention
(the probe never drives SWDIO while the target does), SWDIO changes only while SWCLK is low, ≥ 100 ns setup before
each rising edge, SWCLK phases ≥ 100 ns.

**Evidence**
| check | result |
|---|---|
| `test_swd_connect_and_memory`: line reset + JTAG-to-SWD + line reset; DPIDR; ABORT; power-up (CTRL/STAT acks read back); AP IDR through SELECT + posted read + RDBUFF; CSW 32-bit auto-increment; write 4 words of target RAM (0xDEADBEEF, 0, 0xFFFFFFFF, 0x12345678) and read them back with posted DRW reads + RDBUFF; documented SWCLK timing | **PASS RTL, PASS gate level** |
| `test_swd_wait_fault_protocol_error`: a non-DPIDR first access gets no answer and locks out until a line reset; AP access before power-up → FAULT + STICKYERR, cleared by ABORT; WAIT twice then OK on retry; a write with bad data parity is dropped, then FAULT (WDATAERR) until ABORT WDERRCLR; a bus error shows up as FAULT on the next AP access (posted); a request with bad parity → no answer (ACK 111), locked out, recovered by a line reset | **PASS RTL, PASS gate level** |
| formal `fw_swd.sby` (k-induction, unbounded, any host commands and data, any target answers on SWDIO, any FIFO timing, any soft reset): S1 only P0/P1 driven, SWCLK stays driven, never halts; S2 SWDIO changes only while SWCLK is low; S3 SWCLK low exactly 2 ticks, high ≥ 3; S4 turnaround discipline: after a release SWDIO stays released for the next 5 rising edges (turnaround + 3 ACK + turnaround), and if still released at the 6th (a read) through the 38th (32 data + parity + turnaround) | **PASS** (3,667-state generated invariant; the Python mirror of the monitor passes too). Cover reaches the start of a read data phase (step 90) and a write / no-data path (step 85). |
| formal negative control (`formal/negctl.sh`, command in its header): the read path skips its final turnaround (`jmp trn` → `jmp top`); invariant regenerated as the plain reachable set | **FAILS as expected** on S4 (read phase, edge 38). The Python mirror reports "SWDIO driven in the read phase (edge 38)" |
| firmware mutation (`docs/fw_mutants_swd.md`) | **129/173 killed** in the recorded run, **130/173** after a test-bench fix. The 43 remaining survivors are argued equivalent, none proven: 40 add one tick to an instruction that runs while SWCLK is high or stopped (SWD has no maximum SWCLK high time), and 3 shorten a turnaround or parity high phase to 375 ns, the same as a data bit. The 44th (deleting the final `jmp top`) was a real test-bench gap: unused program words are X in simulation and Icarus runs X as a no-op. The tests now fill unused words with HALT, and that mutant is killed. The open-drain mutant of the request `out` survived the first run and is now killed, because the model also requires the probe to drive SWDIO at every probe-owned edge |
| not covered | JTAG-to-dormant / dormant wake-up (ADIv6 selection alert); multi-drop SWD (TARGETSEL); overrun detection (ORUNDETECT); a turnaround period other than 1 |

## JTAG probe (`firmware/jtag.pe`, 12 words)

| | |
|---|---|
| pins | P0 = TCK, P1 = TMS, P2 = TDI (push-pull), P3 = TDO (input; the probe never drives it) |
| clock | `clkdiv = 5` at 48 MHz, so 1 tick = 125 ns; one TCK = 7 ticks inside a byte (low 5, high 2) = **1.14 MHz** |
| host use | push one byte per 4 TCK cycles: bit 2i = TDI and bit 2i+1 = TMS of cycle i (LSB first). Pop one byte per byte: TDO of cycles 0..3 in bits 4..7. The host walks the TAP state machine in software, as OpenOCD's bit-bang driver does |
| measured | TCK high **250 ns** on every cycle, low ≥ 625 ns, 875 ns period inside a byte; TMS set 250 ns and TDI 375 ns before the rising edge, both held ≥ 500 ns after it |

**How it works.** The ISA has one output shift register, but JTAG needs two serial streams (TMS and TDI). The host
interleaves them, and each TCK does `out TDI`, `out TMS`, `in TDO`, `set pin TCK 1 [1]`, `set pin TCK 0`. TDO is
sampled while TCK is low, just before the rising edge, so it has been stable since the target changed it on the
previous falling edge. Four cycles fill the top nibble of the ISR, and `push` returns it. This is the "half rate"
cost of a single OSR: 2 bits of host data per TCK.

**Far-end model.** An IEEE 1149.1 TAP written from the standard: the 16-state TAP controller, a 4-bit IR whose
Capture-IR value is 0b0001 (the mandatory '01'), IDCODE (selected by Test-Logic-Reset, 32-bit ID 0x4BA00477), BYPASS
(1 bit, captures 0) and a 32-bit USER register (Capture-DR loads it, Update-DR stores the shifted value). TDO changes
on falling edges and is driven only in Shift-IR/Shift-DR. On every clock it checks: TMS/TDI change only while TCK
is low, ≥ 100 ns setup and hold around each rising edge, TCK phases ≥ 100 ns, and the probe never drives TDO.

**Evidence**
| check | result |
|---|---|
| `test_jtag_idcode_bypass_user`: TAP reset (5 × TMS=1); IDCODE read; IR capture = 0b0001; BYPASS delays a 17-bit pattern by exactly one bit; USER written (0xC0FFEE42), old value (0x0BADF00D) shifted out, then read back while writing 0x12345678; Test-Logic-Reset selects IDCODE again; documented TCK timing | **PASS RTL, PASS gate level** |
| `test_jtag_tap_walk`: one 28-cycle TMS walk that visits all 16 TAP states (Pause-DR/IR, Exit2-DR/IR, Update and Test-Logic-Reset included) and ends in Run-Test/Idle, with zero timing errors | **PASS RTL, PASS gate level** |
| formal `fw_jtag.sby` (k-induction, unbounded, any TMS/TDI stream, any TDO, any FIFO timing, any soft reset): J1 only TCK/TMS/TDI driven, never TDO, TCK stays driven, never halts; J2 TMS/TDI change only while TCK is low; J3 TMS/TDI stable ≥ 2 ticks before every rising edge, TCK high exactly 2 ticks, low ≥ 3 | **PASS** (604-state generated invariant; Python mirror passes; cover reaches rising edges with TMS=1 and TDI=1) |
| formal negative control (`formal/negctl.sh`, command in its header): `out TMS` moved after `in TDO` (TMS set only 1 tick before the rising edge) | **FAILS as expected** on J3 (setup). The Python mirror reports "TMS/TDI setup < 2 ticks" |
| firmware mutation (`docs/fw_mutants_jtag.md`) | **32/38 killed** (recorded run 2026-11-20 22:09 CST, `logs/fw_mutants_jtag.log`). The two open-drain mutants of `out TDI`/`out TMS` survived an earlier run (30/38) and are now killed, because the TAP model also requires the probe to drive TMS and TDI at every rising edge. The 6 survivors are argued equivalent, none proven: 5 add one tick while TCK rests low (start-up, `pull`, `set x`, `push`, `jmp top`; IEEE 1149.1 is fully static, so a longer TCK-low phase is legal) and 1 deletes the initial `set pin TCK 0`, which is already 0 after reset |
| not covered | TRST; adaptive clocking (RTCK); a TDO stream that is not read (the host must pop every byte, or the engine stalls with TCK low) |

## CAN transmitter with arbitration (`firmware/can_tx.pe`, 56 words since 2026-12-07, was 59) and listen-only receiver (`firmware/can_rx.pe`, 16 words)

| | |
|---|---|
| pins | P0 = TXD (push-pull, to a CAN transceiver; 1 = recessive), P1 = RXD (from the transceiver: the bus as seen by everyone). **TXD pull-up assumption:** the firmware drives TXD push-pull from its first instruction (`set oe TXD 1`) to the end of the frame and never releases it, so the frame itself needs no pull-up. A 10 kΩ pull-up to 3.3 V on TXD is still assumed on the board, to hold the bus recessive while the pin is undriven (power-up, reset, monitor mode). Two mutants that make an `out` open-drain (lines 41, 66) give the same bus level only with that pull-up; this is not checked on hardware |
| clock | `clkdiv = 23` at 48 MHz, so 1 tick = 0.5 µs; one bit = 16 ticks = 8 µs = **125 kbit/s**. TXD changes at tick 0 of a bit; RXD is sampled at tick 12 (**75 %**) |
| host use (TX) | push N-1, then N bytes: the frame from SOF to the CRC delimiter, bit-stuffed, with the CRC-15 already in it (the host computes both; the ISA has no XOR), padded **in front** with recessive 1s to a whole number of bytes, MSB first. Pop one readback byte per byte sent (the bus at every sample point), then one more byte whose bit 7 is the **ACK slot** (0 = some node ACKed). FLAG set = **arbitration lost**. The engine halts after each frame; the host soft-resets it (`ctrl` rst) before the next one |
| host use (RX) | pop continuously: raw bus bits from SOF, MSB first, one byte per 8 bits, until 7 recessive bits in a row (end of frame), last byte padded with 1s. The host destuffs, parses and checks the CRC-15 |
| measured | every TXD edge falls exactly on the 8 µs bit grid (384 clocks from SOF, 0 clocks error); frames of 40–115 bits on the bus |

**How it works.** Arbitration needs no new instruction. Each bit is `out TXD`, then `tst TXD` (LB = the bit we sent)
and `jmp lb`. On the "sent 0" path the engine just samples RXD with `in`. On the "sent 1" path it samples RXD and
`jmp lb ok`; falling through means it sent recessive and read dominant: another node with a lower ID is
transmitting. The engine then stops driving (TXD stays recessive), sets FLAG, and jumps straight into the receive loop
at the same point in the bit, so the readback stream simply continues with the winner's frame. Both paths take the
same number of ticks, so the bit grid never moves. Bit 8 of each byte has its own copy of the check, because that is
where the next byte is pulled and the readback byte is pushed. After the CRC delimiter the transmitter also falls
into the receive loop: the first bit it samples there is the ACK slot.
The receive loop counts recessive bits in Y (reset by every dominant bit); the 7th in a row is the end of frame
(bit stuffing never allows more than 5 inside a frame).

![CAN arbitration loss, from the RTL simulation](img/can_arbitration_loss.png)

*An arbitration loss, drawn from the VCD of `test_can_tx_arbitration` (RTL simulation; no hand-drawn edges;
`tools/wave_can_arb.py`, also as [SVG](img/can_arbitration_loss.svg)). The chip sends ID 0x123 while the other node sends
0x122. Both IDs agree until the last ID bit (bus bit 11): the chip sends recessive (1) but reads dominant (0), so it
releases TXD for the rest of the frame and keeps sampling RXD. The bytes it reads back decode as the winner's frame (0x122).*

**Far-end model.** A two-node CAN bus written from ISO 11898-1: the transceiver (RXD = TXD AND the other node, every
clock: wired-AND, dominant wins) plus one more CAN node. The node hard-syncs on SOF, samples at 75 %, destuffs,
parses the base frame (ID, RTR, DLC, data) and checks the CRC-15 (polynomial 0x4599; the test asserts the catalogue
check value CRC-15/CAN("123456789") = 0x059E). It ACKs (dominant in the ACK slot) only a frame whose CRC is correct.
It can also transmit its own frame, either starting together with the chip's SOF (to arbitrate) or on its own after a
3-bit intermission; while transmitting it checks every bit it reads back, and it drops out when it loses
arbitration. It records every TXD edge relative to SOF and the TXD level at every sample point.

**Evidence**
| check | result |
|---|---|
| `test_can_tx_ack_and_crc`: 5 frames (ID 0x123 with 4 bytes; 0x000 with 8 × 0x00, heavy stuffing; 0x7F0 and 0x198 with no data, 0x198 needs no padding so its first bit is SOF; 0x456 with a deliberately wrong CRC). The node decodes each one; the 4 good ones are ACKed and the engine reads ACK = 0; the bad one is not ACKed and the engine reads ACK = 1; the readback equals the sent stream; every TXD edge is on the bit grid | **PASS RTL, PASS gate level** |
| `test_can_tx_arbitration`: chip 0x123 against node 0x122, both starting together. The chip loses at ID bit 10 (sent recessive, read dominant), sets FLAG, never drives dominant again, and its readback stream decodes as the node's frame (0x122, 3 bytes, CRC OK). Then chip 0x100 against node 0x200: the node loses at ID bit 1, ACKs the chip's frame, and the chip sees the ACK. Then chip 0x2A5 against node 0x2A4: the chip loses on the last bit of a stream byte (the second copy of the check) and receives the node's 8-byte frame intact | **PASS RTL, PASS gate level** |
| `test_can_rx_listen_only`: the node sends 4 frames back to back with a 3-bit intermission (0x123 4 bytes, 0x000 8 bytes, 0x7FF 1 byte, 0x555 no data); the engine never drives a pin (`uio_oe` = 0 throughout), there are no bytes outside frames, and the host recovers all 4 frames with correct CRC-15 | **PASS RTL, PASS gate level** |
| firmware mutation, transmitter (`docs/fw_mutants_can_tx.md`, `docs/fw_mutants_can_tx_rerun.md`, `docs/fw_mutants_can_tx_rerun_1129.md`) | **156/177 killed** on the 56-word firmware since 2026-12-07 (see the 1207 row below). 159/186 on the 59-word firmware since 2026-12-04 (`set y 7` -> 8 killed by the new lost-arbitration byte-boundary case in `test_can_tx_end_of_frame`, `logs/can_tx_mutant_y8_1204.log`). **158/186** on the 2026-12-01 firmware (full run of all 186, `docs/fw_mutants_can_tx_1201.md`, `logs/fw_mutants_can_tx_1201.log`, finished 22:42 CST; see the full-run row below). **162/186** on the old firmware since 2026-11-30 (re-run of the 29 survivors against `test_can_tx_end_of_frame`, below: 5 more killed, `docs/fw_mutants_can_tx_rerun_1130.md`). **157/186** on 2026-11-29 (re-run of the 50 survivors against `test_can_tx_clock_mismatch`, below: all 19 sample-point survivors plus 2 more killed). History: **136/186 killed** (2026-11-25 CST). First pass 127/186 (`logs/fw_mutants_can_tx.log`). Two of its survivors showed a real test gap: losing arbitration on bit 8 of a stream byte (the second copy of the check) was never exercised. A third arbitration case was added (loss at stream bit 15, then an 8-byte winner frame), plus a check of the whole byte after the stream; re-running the 59 survivors against the new tests killed 9 more (`logs/fw_mutants_can_tx_rerun.log`; tests only gained cases and assertions). The 50 survivors were then argued equivalent, none proven: 19 move a sample point or one bit's end by one tick (69–81 % stays inside the bit with an ideal bus and a matched clock; **all 19 killed on 2026-11-29 by `test_can_tx_clock_mismatch`, so they were not equivalent**); 10 change the end-of-frame threshold Y (6–8 recessive bits are all valid; bit stuffing caps runs at 5, and the RTR/IDE bits after a lost ID bit are dominant; **this argument was incomplete: 2 were killed on 2026-11-29 and 2 more on 2026-11-30, see below**); 9 change only the padding after the end of frame (the host never reads pad bits); 8 only delay start-up or drop the `set oe` that the first `out` makes redundant; 3 make an `out` open-drain (same bus level with the pull-up on TXD); 1 (`set pin TXD 1` at the ACK slot deleted) survives the tests but **fails the proof** (negative control NC3 below) |
| `test_can_rx_clock_mismatch` (added 2026-11-27): the node's bit time is a few tenths of a percent off and/or every recessive bus edge is up to 25 % of a bit late; the chip (listen-only, 75 % sample point, hard sync on SOF only) must still recover every frame with a good CRC-15. Cases (3 short frames each, 0x123 no data, 0x555 1 byte, 0x7F0 1 byte): matched clock; node **0.4 % fast**; node **1.7 % slow**; recessive edges **96 clocks (4 ticks, 25 % of a bit) late**; node 0.3 % slow with edges 48 clocks late. A sweep on the golden firmware (`logs/can_mismatch_sweep_1127.log`) passes from -0.4 % to +1.7 % and fails at +2.0 %; the two outer cases sit just inside that window on purpose | **PASS RTL, PASS gate level** |
| listen-only mutation survivors re-run against the clock-mismatch test (`logs/fw_mutants_can_rx_rerun_1127.log`) | the 3 sample-point survivors (`wait 0 RXD [1]` = tick 13, `set x 7 [9]` = tick 11, `set x 7 [11]` = tick 13) are now **all KILLED in simulation** (late sample point fails the 0.4 %-fast case, early one the 1.7 %-slow case). Other 7 survivors still survive (3/10 re-run killed) |
| `test_can_tx_clock_mismatch` (added 2026-11-29): the chip transmits with `can_tx.pe`; the node hard-syncs on the chip's SOF, samples at 75 % of its own bit and ACKs good frames. ACK cases (chip 0x123): matched clock; ACKer **0.4 % fast**; ACK released **276 clocks (11.5 ticks, 72 % of a bit) late**: the node must decode the frame with a good CRC-15 and ACK it, and the chip must read back its own stream and the byte after it as ACK + 7 recessive bits. Arbitration-loss cases (chip 0x123 vs winner 0x122, loss on bits 1..7 of a byte; chip 0x2A5 vs 0x2A4, loss on bit 8): matched; winner **0.4 % fast**; winner **1.2 % slow**: FLAG set and the chip's readback decodes as the winner's frame with a good CRC-15. Golden sweep (`logs/can_tx_mismatch_sweep_1129.log`): ACK read OK from 0.9955x and up to 282 clocks late; winner received up to 1.2 % slow, fails at 1.3 %. The 72 %-late and 1.2 %-slow cases are boundary cases that pin the 75 % point, not typical bus conditions | **PASS RTL** (`logs/test_protocols_rtl_1129.log`), **PASS gate level** (`logs/test_protocols_gl_1129.log`) |
| transmitter mutation survivors re-run against it (`logs/fw_mutants_can_tx_rerun_1129.log`) | **21/50 killed**: all 19 sample-point survivors (ACK path lines 44, 58-62: +1 tick fails the 0.4 %-fast ACKer, -1 tick the 276-clock-late ACK; loss path lines 34-36, 52-56, 73: late fails the fast winner, early the slow winner) and the deletions of `set y 6` on lines 53 and 61 (they also move the next sample one tick early). 29 survive: 8 end-of-frame count, 9 padding, 8 start-up, 3 open-drain, 1 undriven ACK slot (fails the proof) |
| end-of-frame test, transmitter (`test_can_tx_end_of_frame`, 2026-11-30, test-only) | 1) a receiver's error flag (6 dominant bits, then an 8-bit recessive delimiter) starting at end-of-frame (EOF) bit 6, as after a local form error at EOF bit 5 (ISO 11898-1): the readback after the stream must be exactly `0 1 1 1 1 1 1 0 0 0 0 0 0 1 1 1 1 1 1 1 1 1 1 1`, so the host sees the flag and can retransmit. 2) the same flag at EOF bit 7 (a frame is valid for its transmitter only after EOF bit 7): on 2026-11-30 the engine had already halted, readback `0 1 1 1 1 1 1 1` (pinned known limit); **since the 2026-12-01 fix** the readback must be `0 1 1 1 1 1 1 1 0 0 0 0 0 0 1 1 1 1 1 1 1 1 1 1` (flag seen). 3) chip 0x100 (no data) loses at ID bit 3 of the first stream byte to 0x0F8, whose ID then has 5 recessive bits and a stuff bit; the chip receives 0x0F8 intact. **PASS RTL** (`logs/test_protocols_rtl_1130.log`) |
| end-of-frame fix, transmitter (2026-12-01, firmware only, 59 words before and after) | receive loop (`firmware/can_tx.pe` line 71): a dominant bit resets the recessive-run counter to 7 (was 6), so after a dominant ACK the engine reads ACK delimiter + EOF bits 1..7 and halts at the 8th recessive bit; the host reads one more byte (it reads until HALT). A recessive ACK slot still starts at Y = 6 (ends at EOF bit 5: unacknowledged, the host retransmits anyway). Tests updated: ACKed frames read back `0` + 15 x `1`, EOF-7 flag must be seen. `test_protocols` **21/21 RTL** (`logs/test_protocols_rtl_1201.log`); `fw_can_tx.sby` prove **PASS** (`logs/fw_can_tx_prove_1201.log`, invariant regenerated); **21/21 GL** (`logs/test_protocols_gl_1201.log`); negative controls NC1-NC3 fail as expected (`logs/negctl_can_1201.log`); cover **PASS** (`logs/fw_can_tx_cover_1201.log`, 46 min 43 s: lost arbitration at step 25, ACK slot at step 141); full mutation run below |
| full mutation run on the fixed firmware (`logs/fw_mutants_can_tx_1201.log`, `docs/fw_mutants_can_tx_1201.md`, all 186 mutants, env vars unset) | **158/186 killed**. All 24 earlier survivors survive; line 71 `set y 7` -> 6 (undoing the fix) is killed. 4 earlier kills now survive: line 78 `jmp x-- pad` deleted / `nop`, line 81 `in RXD msb` deleted (padding), line 71 `set y 7` -> 8. Argument: PUSH does not clear the ISR (`src/pe_core.v`, op5 arg 1), so the pushed byte is the last 8 samples; after a dominant bit the frame now ends with 8 recessive samples, so the last byte is 0xFF with or without padding (before the fix the run was 7 and the 8th bit could be dominant). The pad loop (3 ticks per sample, up to 7 samples) and a 9th recessive sample differ only if the bus goes dominant within about 22 ticks after the last sample, i.e. an overload flag in intermission bits 1-2; for an unacknowledged frame (7-bit run) the deleted-pad byte's top bit is the CRC-delimiter readback instead of a pad sample, both recessive on a correct bus. **Argued equivalent, not proved**. The padding is now redundant (3 words); removing it is a firmware change, deferred |
| end-of-frame check of the 4 new survivors (2026-12-03, `tools/can_tx_eof_equiv.py`, `docs/can_tx_eof_equiv_1203.md`, `logs/can_tx_eof_equiv_1203.json`; simulation of the RTL, not a proof) | firmware, the 4 survivors and a control (`set y 7` -> 6) side by side on the real core; 10 frames (2 won, 8 lost, all 8 byte alignments of the frame end) x all 4096 levels of the 12 bits after the CRC delimiter = 40,960 runs; compared: RX bytes read until HALT, FLAG, pins. Legal end (ACK delimiter, EOF, intermission 1-2 recessive): line 78 deleted / `nop` (one program) and line 81 deleted **0/40 differ** (equivalent on a legal bus, these frames); line 71 `set y 7` -> 8 **6/40 differ** (lost arbitration with the 8th recessive bit at the end of a byte: one extra byte), so **not equivalent**, a test gap; control 8/40 differ. With an overload flag: 38/120, 38/120, 68/120, 44/120 differ; with an error flag: 282, 282, 4,813, 5,604 of 40,800. Official score unchanged: **158/186** |
| lost arbitration, frame end on a byte boundary (2026-12-04, test only: `test_can_tx_end_of_frame` case 4 + exact byte count after every lost arbitration in `test_can_tx_arbitration` and `test_can_tx_end_of_frame`) | chip 0x7F0 [01 02] loses to 0x730 [0F F0]; the 8th recessive bit is readback bit 63 (end of byte 8). Firmware: 8 bytes, PASS (`logs/can_tx_eof_tests_golden_1204.log`). `set y 7` -> 8: 9 bytes, FAIL (`logs/can_tx_mutant_y8_1204.log`), so killed: **159/186**. Control `set y 7` -> 6 fails all 4 CAN TX tests. |
| full mutation run on the 56-word firmware (`docs/fw_mutants_can_tx_1207.md`, `logs/fw_mutants_can_tx_1207.log`, all 177 mutants, done 22:45 CST Dec 7, tests unchanged) | **156/177 killed** (21 survivors; the 3 padding and 6 padding-timing survivors are gone with the padding). Survivors: 8 start-up (lines 24-29), 3 open-drain (lines 30, 41, 66), 6 end-of-frame count (lines 37, 56, 64 ±1; shown equivalent on a legal bus by simulation, `docs/can_tx_endcount_equiv_1205.md`), 1 undriven ACK slot (line 61; fails proof K4), and 3 tail mutants (`push [1]` line 79, `halt` deleted or `halt [1]` line 80), triaged 2026-12-09 by simulation: both halt mutants identical to the real firmware (deleted `halt` = the HALT padding the host loads), `push [1]` identical bytes with HALT one tick later (`docs/can_tx_tail_equiv_1209.md`, `logs/can_tx_tail_equiv_1209.log`, 40,960 runs each, simulation not proof). Not proved. **2026-12-10:** the 8 start-up and 3 open-drain survivors were also checked by simulation, 40,960 runs each (`docs/can_tx_startup_equiv_1210.md`, `logs/can_tx_startup_equiv_1210.log`): resolved bus level identical in all; the 6 delay mutants only start the frame one tick later; open-drain lines 41 and 66 release the driver instead of driving recessive (same level only with a TXD pull-up, not documented for the part: assumption). Not proved |
| full mutation re-run against the 2026-12-04 tests (`docs/fw_mutants_can_tx_1204.md`, `logs/fw_mutants_can_tx_1204.log`, all 186, done 23:46 CST Dec 4) | **159/186 killed**, as expected: the 27 survivors are the 24 old ones plus the 3 padding mutants |
| end-of-frame count check of the 6 older survivors (2026-12-05, `tools/can_tx_eof_equiv.py` with `SET=endcount`, `docs/can_tx_endcount_equiv_1205.md`, `logs/can_tx_endcount_equiv_1205.json`; simulation of the RTL, not a proof) | `set y 6` -> 5/7 at line 36 (lost on bits 1-7) and line 55 (lost on bit 8): **identical** host bytes and timing on all 73,728 runs (18 frames x 4096 end patterns, error and overload flags included). Line 63 (ACK slot) -> 5/7: same bytes on every legal and overload pattern; differ only with an error flag at EOF bit 5 (64/8,160) or 6 (32/8,160) after an unACKed frame. Control `set y 7` -> 6 differs on legal patterns. Reachability control (`set y 6` -> 0, `logs/can_tx_endcount_reach_1205.log`): lines 36 and 55 change the bytes in 4/8 of their frames. Score stays 159/186. |
| transmitter mutation survivors re-run against it (`logs/fw_mutants_can_tx_rerun_1130.log`, `docs/fw_mutants_can_tx_rerun_1130.md`) | **5/29 killed**: `set y 6` -> 5 in the receive loop (line 69: halts at EOF bit 5, misses the flag), `set y 6` deleted after a loss on bits 1..7 (line 34: Y keeps the byte counter 4 and the frame "ends" inside the winner's ID), and 3 padding mutants (lines 76 x2, 79: the flag case ends 4 bits into a byte). 24 survive: 6 end-of-frame count (lines 34/53 ±1: argued equivalent for any loss caused by another node's frame, because the next dominant bit resets Y and stuffing allows at most 5 recessive bits in a row before it; line 61 ±1: matters only for an unacknowledged frame, which the host retransmits anyway, argued harmless), 6 padding timing, 8 start-up, 3 open-drain, 1 undriven ACK slot (fails the proof) |
| firmware mutation, listen-only receiver (`docs/fw_mutants_can_rx.md`) | **42/52 killed** on 2026-11-25 CST (`logs/fw_mutants_can_rx.log`), **45/52** after the 2026-11-27 clock-mismatch test (3 more killed, below). Two first-draft weaknesses were fixed before this run: a redundant `set y 6` was removed, and the test now rejects bytes outside frames (that kills "`wait 0 RXD` deleted"). The 10 survivors of the first run were argued equivalent: 3 move the sample point by one tick (**now killed by the clock-mismatch test; they were not equivalent under a mismatched clock**), 1 sets the end-of-frame threshold to 8, 6 change only the padding |
| formal `fw_can_tx.sby` (k-induction, unbounded; any header and bit stream, **any RXD** (any bus, any other node), any soft reset; TXD reads back what is driven; the host keeps the TX FIFO non-empty at the mid-frame `pull` and the RX FIFO non-full at the readback `push`): K1 only TXD is driven; K2 every TXD edge is a multiple of 16 ticks after the previous one (one bit grid per frame, including the ACK-slot edge); K3 once an arbitration-lost branch is taken, TXD stays recessive until reset; K4 once the transmitter reaches the ACK slot, TXD stays recessive until reset | **PASS** (2026-11-25, 80 s, 2910-state generated invariant; the Python mirror in `tools/fwinv.py` (`cantx`) passes the same claims). `cover` (depth 160) **PASS** (`logs/fw_can_tx_cover_1125.log`, 42 min 30 s): "lost arbitration, now receiving the winner" reached at step 25, "sent to the end, sampling the ACK slot" reached at step 141. So K3 and K4 are not vacuous under the harness assumptions |
| formal negative controls (`logs/negctl_can_1125.sh`, results `logs/negctl_can_1125.log`) | NC1 after a lost bit, keep transmitting (`jmp bit [11]` → `jmp txi`): **FAILS as expected** on K3. NC2 one bit a tick short (`mid: jmp chk [7]` → `[6]`): **FAILS as expected** on K2. NC3 ACK slot not forced recessive (`set pin TXD 1` → `nop`): **FAILS as expected** on K4. The Python mirror rejects all three too ("TXD dominant after arbitration was lost", "TXD edge 10 ticks after the previous one", "TXD dominant after the CRC delimiter") |
| formal `fw_can_rx.sby` (k-induction, unbounded; **any RXD** (any bus, any glitch, any sender), any soft reset; the host keeps the RX FIFO non-full at every `push`): R1 listen-only: no pin is ever driven (`pins_oe` = 0, so TXD stays released); R2 every bus sample is 12 ticks (75 %) after the SOF edge, mod 16, and consecutive samples in a frame are exactly 16 ticks apart (no bit skipped or sampled twice); R3 the receiver ends a frame only after at least 7 recessive samples in a row, or right after a false SOF (the SOF sample itself was recessive: a glitch); R4 every pushed byte holds exactly 8 bits | **PASS** (2026-11-26, about 20 s, 1302-state generated invariant from `tools/fwinv.py … exact canrx`; the checked Python mirror passes the same claims; `logs/fw_can_rx_prove_1126.log`). `cover` (depth 200) **PASS** (`logs/fw_can_rx_cover_1126.log`, 11 min 54 s): a real frame ended after 7 recessive samples at step 129, a frame byte pushed at step 130 |
| formal negative controls, receiver (`logs/negctl_canrx_1126.sh`, results `logs/negctl_canrx_1126.log`) | NC1 drive TXD at the end of each frame: **FAILS as expected** on R1. NC2 first sample a tick early (`set x 7 [10]` → `[9]`): **FAILS** on R2. NC3 skip one bit after every byte (a 32-tick gap at the right phase): **FAILS** on R2. NC4 end of frame after 6 recessive bits (`set y 6` → `5`): **FAILS** on R3. NC5 9-bit bytes (`set x 7` → `8` after `push`): **FAILS** on R4. The checked Python mirror rejects all five. A sixth, 17-tick bits, is **inconclusive in SBY** (20417-state invariant, Yosys stops with an error), though the mirror rejects it; `formal/negctl.sh` now reports such tool errors as INCONCLUSIVE instead of counting them as a fail |
| receiver mutation survivors vs. the new claims (`logs/canrx_survivors_mirror_1126.log`; checked Python mirror only, not SBY) | the 3 survivors that move the sample point by one tick (`wait 0 RXD [1]`, `set x 7 [9]`, `set x 7 [11]`) are **rejected** (sample at tick 11 or 13, not 12). The other 7 are accepted, as they should be: the end-of-frame threshold of 8 (R3 says "at least 7") and 6 that only change the timing of the padding or the return to idle |
| not covered | ACKing other nodes' frames, error frames and fault confinement, automatic retransmission (all need real-time CRC-15 or error counters: see *CAN scoping*); soft resynchronisation (hard sync on SOF only, so the receiver's clock must match the sender's to about 0.2 % over a 130-bit frame; simulated window for 50-60-bit frames: -0.4 % .. +1.7 %); no hardware test; the CAN node cannot ACK or send error frames without on-chip CRC-15, and stuffing/CRC are done by the host; extended (29-bit) IDs were not tested, though the transmitter is format-agnostic (the host builds the bits); a host that does not keep both FIFOs serviced (the engine stalls mid-bit) |

## Why these protocols

- **WS2812** has no clock line, and the bit value is encoded in pulse *width* at a 125 ns
  resolution. That tests the engine's cycle-exact timing, which a UART-style block can't do.
- **1-Wire** uses a single open-drain line for both directions, with time-slot signalling, a reset
  and presence handshake, and a slave that answers inside the master's slot. That tests
  open-drain OUT, IN sampling and long counted delays together.
- **PS/2** flips the usual roles: the chip is the *device* and drives the clock, with
  open-drain lines, odd parity computed with no XOR instruction, and a host that can inhibit.
  The bidirectional version also *receives* commands on the same two wires while still generating the clock.
- **SWD** is a bidirectional half-duplex bus with turnarounds, a 3-bit handshake, and variable-length packets
  that depend on the handshake. It makes the chip a debug probe that can read and write a microcontroller's memory.
- **JTAG** needs two serial output streams from an engine that has one shift register; the host interleaves them.
- **CAN** is a multi-master bus: every transmitter reads back each bit it sends, and the one that sends recessive
  while the bus is dominant must stop at once, mid-frame. The engine does this with `tst` and two equal-length
  branch paths, and keeps listening to the winner.

None of them was a design target when the ISA was frozen. All fit in the 64-word program
memory.

## Next candidates and what the ISA allows (assessed 2026-11-20)

| protocol | fits the current ISA? | notes |
|---|---|---|
| PS/2 host → device commands, PS/2 host role | yes | **done** both directions (`ps2_device_bidir.pe`, above). PS/2 *host* role not done |
| SWD | **done** (above) | the host computes the parities and decides the data phase after the ACK (no compare instruction) |
| JTAG | **done** (above), at half rate | the host packs TMS/TDI pairs, 4 TCK cycles per byte |
| CAN | **done** (above): transmitter with arbitration-loss and ACK detection + listen-only receiver; full node with ACK: yes with the CRC-15 unit and 128-word memory (`can_node.pe`, PR #67, merged 17 December), no on the 64-word core | bit timing and arbitration readback work, and arbitration loss is detectable **without** an ISA change (`tst` + PC paths). The host precomputes stuffing and CRC-15. A receiver that ACKs needs real-time CRC-15, which the ISA can't compute. See *CAN scoping* below for the smallest ISA change |

## CAN scoping (2026-11-23, paper analysis; implemented and tested 2026-11-25, see the CAN section above)

The instruction sequences below (`tst`, `within RXD 0 0`, the arbitration branch) assemble with `tools/peasm.py`.
That is a syntax check only; nothing was simulated.

This corrects the earlier row in the table above. That row said that detecting lost arbitration needs a new JMP
condition. It does not. The existing `tst PIN` instruction (CHK EXPECT with code 0: `lb <= pin`, no violation, ISR
untouched) and the PC-path trick used for PS/2 parity are enough. `pins_in` reads the pad, so the engine can read back
what it drives, as PS/2 already does.

Assumed setup: an external transceiver (TXD output, RXD input, two `uio` pins), 125 kbit/s, `clkdiv = 23`
(1 tick = 0.5 µs, 16 ticks per bit, sample point at tick 12 = 75 %).

| CAN piece | fits the current ISA? | how (or why not) |
|---|---|---|
| bit timing, sample point | yes | fixed 16-tick bit with instruction delays, as in every other firmware |
| hard sync on SOF | yes | `wait 0 RXD` on the idle bus |
| soft resync on recessive → dominant edges | likely | after a sampled 1, `within RXD 0` (CHK WITHIN, code 0) waits for the edge with a Y-tick budget, then continues on time if no edge comes. Not yet checked against the 0.5 µs quantization |
| bit stuffing (TX), CRC-15 (TX) | host | the host sends the stuffed bit stream with CRC already in it (the ISA has no XOR) |
| arbitration-loss detection | **yes, no ISA change** | per bit: `out TXD`, `tst TXD`, `jmp lb sent1`. On the sent-1 path: `tst RXD`, `jmp lb ok`. Falling through means a recessive 1 was sent and a dominant 0 was read, so arbitration is lost: release TXD and report it (FLAG or a marker byte) |
| ACK slot check (as transmitter) | yes | at the ACK slot, `tst RXD`; dominant = some node ACKed |
| receive, listen-only | yes | raw samples shifted into ISR and pushed. The host destuffs and checks CRC. Limit: the RX FIFO is 4 deep (32 bits = 256 µs at 125 kbit/s), so the host must pop continuously or `push` stalls the bit timing |
| receive **with ACK** (a full CAN node) | **yes, with the CRC-15 unit and 128-word memory** (`can_node.pe`, `test_can_node`, simulation on the RTL and at gate level; see docs/IMEM_CRC.md). Before that hardware (PR #67, merged 17 December): no | the receiver must drive a dominant ACK in the bit right after the CRC delimiter only if the CRC was correct. That needs CRC-15 in real time on chip. With no XOR, and 2^15 CRC states (too many for PC-path duplication in 64 words), the engine can't compute it. Error frames (stuff/form errors) need consecutive-bit counting that is just as costly |

**Smallest ISA change for a full CAN node:** one 15-bit CRC register (the 8-bit ISR is too small) and three
variants of the MISC NOP encoding (sub-op 3 has spare argument bits): `crcclr` (CRC <= 0), `crcstep` (shift in LB
with the CAN polynomial 0x4599) and `crctst` (LB <= CRC == 0, then an ordinary `jmp lb`). No new opcode and no new
JMP condition. That is an RTL change. It would need the full local 8x4 hardening, precheck and GL again, so it is out of scope
for the frozen RTL. **Plan without any RTL change:** a CAN *transmitter with arbitration-loss and ACK detection* plus a
*listen-only receiver*, tested against a two-node CAN bus model (wired-AND, a competing node with a lower ID).
