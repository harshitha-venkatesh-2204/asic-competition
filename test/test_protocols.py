# SPDX-License-Identifier: Apache-2.0
"""Protocols added after the core was frozen: firmware only, no RTL change.

Each test drives the unmodified chip (RTL or gate-level netlist) through the host SPI port and
checks the pins against an independent Python model of the far-end device. Expected values come
from the test stimulus and the device datasheet, never from the RTL.
"""
import os
import random
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, RisingEdge
from test import setup, bus, set_ext, ST_TX_FULL, ST_RX_EMPTY, ST_TX_EMPTY, ST_FLAG, ST_HALT

CLK_PS = 20834                      # 48 MHz, the project clock (info.yaml clock_hz)
CLK_NS = CLK_PS / 1000.0


def halt_fill(words):
    """Program memory has no reset: fill the unused words with HALT, as a host should, so a
    program that runs off its end halts instead of executing power-up garbage (in simulation
    the words are X, which Icarus would execute as no-ops)."""
    return list(words) + [0xE000] * (64 - len(words))


# ---------------------------------------------------------------- WS2812
# WS2812B datasheet (Worldsemi, rev. V5): T0H 0.4 us, T1H 0.8 us, T0L 0.85 us, T1L 0.45 us, each
# +-150 ns; RES (latch) low >= 50 us (>= 280 us on WS2812B-V5). The model below is a chain of LEDs:
# after a reset gap the first LED keeps the first 24 bits (G, R, B, MSB first) and forwards the rest.
WS_T0H, WS_T1H, WS_T0L, WS_T1L, WS_TOL = 400, 800, 850, 450, 150
WS_RES_NS = 50_000


class Ws2812Chain:
    """Decodes DIN by measuring every high and low pulse; strict datasheet timing."""

    def __init__(self, dut, pin, nleds):
        self.dut, self.pin, self.n = dut, pin, nleds
        self.frames = []            # list of latched frames: [(g, r, b), ...]
        self.bits = []
        self.errors = []
        self.highs = set()
        self.lows = set()

    def _latch(self):
        if self.bits:
            if len(self.bits) % 24:
                self.errors.append(f'frame of {len(self.bits)} bits is not a multiple of 24')
            leds = []
            for i in range(0, len(self.bits) - 23, 24):
                v = int(''.join(map(str, self.bits[i:i + 24])), 2)
                leds.append((v >> 16, (v >> 8) & 0xFF, v & 0xFF))
            self.frames.append(leds[:self.n])
        self.bits = []

    async def run(self):
        dut, pin = self.dut, self.pin
        prev = (bus(dut) >> pin) & 1
        t = 0                        # clocks spent at the current level
        last_bit = None
        while True:
            await RisingEdge(dut.clk)
            v = (bus(dut) >> pin) & 1
            if v == prev:
                t += 1
                if not v and t * CLK_NS >= WS_RES_NS and self.bits:
                    self._latch()
                    last_bit = None
                continue
            ns = t * CLK_NS
            if prev == 1:            # falling edge: classify the high pulse
                self.highs.add(round(ns))
                if abs(ns - WS_T0H) <= WS_TOL:
                    last_bit = 0
                elif abs(ns - WS_T1H) <= WS_TOL:
                    last_bit = 1
                else:
                    self.errors.append(f'high pulse {ns:.0f} ns is neither T0H nor T1H')
                    last_bit = None
                if last_bit is not None:
                    self.bits.append(last_bit)
            else:                    # rising edge: the low pulse that ended a bit (not a reset gap)
                if last_bit is not None and ns < WS_RES_NS:
                    self.lows.add(round(ns))
                    want = WS_T1L if last_bit else WS_T0L
                    if abs(ns - want) > WS_TOL:
                        self.errors.append(f'low after a {last_bit} bit is {ns:.0f} ns, want {want}+-{WS_TOL}')
            prev, t = v, 1


async def ws_setup(dut):
    cocotb.start_soon(Clock(dut.clk, CLK_PS, unit='ps').start())
    h = await setup(dut, None, 0, clock=False)
    from test import fw
    await h.load(halt_fill(fw(os.environ.get('WS2812_FW', 'ws2812.pe'))))   # override: mutation runs
    await h.clkdiv(5)                # 48 MHz / 6 = 8 MHz tick = 125 ns
    await h.ctrl(run=1)
    return h


async def ws_send(h, leds):
    for g, r, b in leds:
        for byte in (g, r, b):
            while (await h.status()) & ST_TX_FULL:
                pass
            await h.push([byte])


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def test_ws2812_chain(dut):
    """Two frames to an 8-LED chain, separated by a 300 us latch gap; strict datasheet timing."""
    h = await ws_setup(dut)
    model = Ws2812Chain(dut, 0, 8)
    cocotb.start_soon(model.run())
    rnd = random.Random(2812)
    f1 = [(0x00, 0x00, 0x00), (0xFF, 0xFF, 0xFF), (0x80, 0x01, 0x55), (0xAA, 0x0F, 0xF0)] + \
         [tuple(rnd.randrange(256) for _ in range(3)) for _ in range(4)]
    f2 = [tuple(rnd.randrange(256) for _ in range(3)) for _ in range(8)]
    for f in (f1, f2):
        await ws_send(h, f)
        await ClockCycles(dut.clk, int(300_000 / CLK_NS))     # >= 280 us reset: latch
    assert not model.errors, model.errors[:5]
    assert model.frames == [f1, f2], model.frames
    # exactly two pulse shapes and two bit-low shapes, all inside the datasheet windows
    assert len(model.highs) == 2 and len(model.lows) == 2, (model.highs, model.lows)
    dut._log.info(f'WS2812 high pulses {sorted(model.highs)} ns, bit lows {sorted(model.lows)} ns')


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def test_ws2812_idle_low_and_partial_refill(dut):
    """Idle DIN stays low (no spurious pulse); a single-LED frame latches only after a >= 50 us low gap."""
    h = await ws_setup(dut)
    model = Ws2812Chain(dut, 0, 1)
    cocotb.start_soon(model.run())
    await ClockCycles(dut.clk, 2000)
    assert (bus(dut) & 1) == 0 and int(dut.uio_oe.value) & 1, 'DIN driven low while idle'
    assert model.frames == [] and not model.bits
    await ws_send(h, [(0x12, 0x34, 0x56)])
    await ClockCycles(dut.clk, int(30_000 / CLK_NS))         # 24 bits x 1.25 us on the wire
    assert model.frames == [], 'no latch while bits are still going out'
    await ClockCycles(dut.clk, int(60_000 / CLK_NS))         # then >= 50 us low: latch
    assert not model.errors, model.errors[:5]
    assert model.frames == [[(0x12, 0x34, 0x56)]], model.frames


# ---------------------------------------------------------------- 1-Wire
# Far-end model: a DS18B20-style slave (Maxim DS18B20 datasheet, 1-Wire timing per AN126):
# presence 30 us after the reset pulse ends, held 120 us (tPDH 15-60, tPDL 60-240); write bits
# sampled 30 us into the slot (window 15-60); a '0' read bit is held low for only 15 us from the
# falling edge (worst case tRDV), so the master must sample inside the first 15 us. The model also checks the master's timing against the datasheet windows:
# reset low >= 480 us, reset recovery >= 480 us, write-1 low 1-15 us, write-0 low 60-120 us,
# slot >= 60 us, recovery between slots >= 1 us.
OW_PIN = 7


def crc8_maxim(data):
    """Dallas/Maxim CRC-8 (x^8 + x^5 + x^4 + 1, reflected), bit-serial as in AN27."""
    crc = 0
    for b in data:
        for _ in range(8):
            mix = (crc ^ b) & 1
            crc >>= 1
            if mix:
                crc ^= 0x8C
            b >>= 1
    return crc


class OwReset(Exception):
    pass


class OneWireSlave:
    def __init__(self, dut, pin, rom7):
        self.dut, self.pin = dut, pin
        self.rom = list(rom7) + [crc8_maxim(rom7)]
        self.scratch = [0x50, 0x05, 0x4B, 0x46, 0x7F, 0xFF, 0x0C, 0x10]   # DS18B20 power-up 85 C
        self.errors, self.log = [], []
        self.lows_us = set()
        self.cyc = 0
        self.last_rise = None        # cycle the line last went high
        self.after_reset = False
        self.resets = 0
        self.hold_us, self.pres_start_us, self.pres_len_us = 15, 30, 120   # tRDV, tPDH, tPDL
        self.nbit = 0                # slots since the last reset (bytes are 8 slots)
        self.last_fall = None
        self.periods = set()         # fall-to-fall inside a byte, us
        self.recovery = set()        # reset release -> first slot, us
        cocotb.start_soon(self._clk())

    async def _clk(self):
        while True:
            await RisingEdge(self.dut.clk)
            self.cyc += 1

    def line(self):
        return (bus(self.dut) >> self.pin) & 1

    def us(self, cycles):
        return cycles * CLK_NS / 1000.0

    async def _wait_level(self, v):
        while self.line() != v:
            await RisingEdge(self.dut.clk)

    async def slot(self, tx_bit=None):
        await self._wait_level(0)
        start = self.cyc
        if self.last_rise is not None:
            gap = self.us(start - self.last_rise)
            if self.after_reset:
                self.recovery.add(round(gap))
            if self.after_reset and gap < 480:
                self.errors.append(f'reset recovery {gap:.1f} us < 480')
            elif not self.after_reset and gap < 1:
                self.errors.append(f'slot recovery {gap:.2f} us < 1')
        if self.last_fall is not None and self.nbit % 8 and not self.after_reset:
            self.periods.add(round(self.us(start - self.last_fall)))
        self.last_fall = start
        self.after_reset = False
        drive = tx_bit == 0
        if drive:
            set_ext(self.dut, self.pin, 0)
        first_high = None                        # master release (only visible when we do not drive)
        for k in range(round(30_000 / CLK_NS)):
            await RisingEdge(self.dut.clk)
            if drive and k == round(self.hold_us * 1000 / CLK_NS):  # default: hold a '0' only 15 us (tRDV)
                set_ext(self.dut, self.pin, 1)
            if first_high is None and self.line() and not drive:
                first_high = self.cyc
        sample = self.line()
        if first_high is None:
            await self._wait_level(1)
            first_high = self.cyc
        self.last_rise = first_high
        low = self.us(first_high - start)
        if low >= 120:
            if low < 480:
                self.errors.append(f'low of {low:.1f} us: neither a slot nor a reset')
            self.lows_us.add(('reset', round(low)))
            await ClockCycles(self.dut.clk, round(self.pres_start_us * 1000 / CLK_NS))   # tPDH
            set_ext(self.dut, self.pin, 0)
            await ClockCycles(self.dut.clk, round(self.pres_len_us * 1000 / CLK_NS))     # tPDL
            set_ext(self.dut, self.pin, 1)
            await RisingEdge(self.dut.clk)
            self.after_reset = True
            self.nbit = 0
            self.resets += 1
            raise OwReset()
        if not drive:
            if sample == 1 and not (1 <= low <= 15):
                self.errors.append(f'write-1 low {low:.1f} us not in 1-15')
            if sample == 0 and not (60 <= low <= 120):
                self.errors.append(f'write-0 low {low:.1f} us not in 60-120')
            self.lows_us.add(('w1' if sample else 'w0', round(low)))
        self.nbit += 1
        return sample

    async def rx_byte(self):
        b = 0
        for i in range(8):
            b |= (await self.slot()) << i
        self.log.append(('rx', b))
        return b

    async def tx_bytes(self, data):
        for b in data:
            for i in range(8):
                await self.slot((b >> i) & 1)
            self.log.append(('tx', b))

    async def function(self):
        f = await self.rx_byte()
        if f == 0x4E:                            # WRITE SCRATCHPAD: TH, TL, config
            for i in range(3):
                self.scratch[2 + i] = await self.rx_byte()
        elif f == 0xBE:                          # READ SCRATCHPAD: 8 bytes + CRC
            await self.tx_bytes(self.scratch + [crc8_maxim(self.scratch)])

    async def transaction(self):
        cmd = await self.rx_byte()
        if cmd == 0x33:                          # READ ROM
            await self.tx_bytes(self.rom)
        elif cmd == 0x55:                        # MATCH ROM
            got = [await self.rx_byte() for _ in range(8)]
            if got == self.rom:
                await self.function()
        elif cmd == 0xCC:                        # SKIP ROM
            await self.function()

    async def run(self):
        while True:
            try:
                while True:
                    await self.slot()            # idle: ignore slots until a reset
            except OwReset:
                pass
            while True:
                try:
                    await self.transaction()
                    while True:
                        await self.slot()
                except OwReset:
                    continue


async def ow_setup(dut):
    cocotb.start_soon(Clock(dut.clk, CLK_PS, unit='ps').start())
    h = await setup(dut, None, 0, clock=False)
    from test import fw
    await h.load(halt_fill(fw(os.environ.get('ONEWIRE_FW', 'onewire.pe'))))
    await h.clkdiv(47)               # 48 MHz / 48 = 1 us tick
    await h.ctrl(run=1)
    return h


async def ow_txn(h, data, timeout_us=20_000):
    """One 1-Wire transaction: returns [presence status] + one read-back byte per byte sent."""
    todo = [len(data) - 1] + list(data)
    got = []
    for _ in range(timeout_us // 20):
        st = await h.status()
        if todo and not st & ST_TX_FULL:
            await h.push([todo.pop(0)])
        elif not st & ST_RX_EMPTY:
            got.append(await h.pop())
            if len(got) == len(data) + 1:
                return got
        else:
            await ClockCycles(h.dut.clk, round(20_000 / CLK_NS))
    raise AssertionError(f'1-Wire transaction timed out: got {got}')


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def test_onewire_read_rom_and_scratchpad(dut):
    """READ ROM (CRC-8 checked), SKIP ROM + WRITE/READ SCRATCHPAD, MATCH ROM hit and miss."""
    h = await ow_setup(dut)
    rom7 = [0x28, 0xA2, 0x3F, 0x11, 0x07, 0x00, 0x00]          # family 0x28 = DS18B20
    dev = OneWireSlave(dut, OW_PIN, rom7)
    cocotb.start_soon(dev.run())
    r = await ow_txn(h, [0x33] + [0xFF] * 8)
    assert r[0] == 0x00, f'presence status {r[0]:#x}'
    assert r[1] == 0x33, 'command byte reads back as written'
    rom = r[2:]
    assert rom == dev.rom and crc8_maxim(rom[:7]) == rom[7], (rom, dev.rom)
    # SKIP ROM, WRITE SCRATCHPAD TH=0x1E TL=0xF6 cfg=0x3F; then read back the 9-byte scratchpad
    r = await ow_txn(h, [0xCC, 0x4E, 0x1E, 0xF6, 0x3F])
    assert r == [0x00, 0xCC, 0x4E, 0x1E, 0xF6, 0x3F], r
    assert dev.scratch[2:5] == [0x1E, 0xF6, 0x3F], dev.scratch
    r = await ow_txn(h, [0xCC, 0xBE] + [0xFF] * 9)
    sp = r[3:]
    assert r[:3] == [0x00, 0xCC, 0xBE] and sp[:8] == dev.scratch and crc8_maxim(sp[:8]) == sp[8], r
    # MATCH ROM with this device's ROM, then READ SCRATCHPAD; and with a wrong ROM: silence (0xFF)
    r = await ow_txn(h, [0x55] + rom + [0xBE] + [0xFF] * 2)
    assert r[-2:] == dev.scratch[:2], r
    bad = rom[:6] + [rom[6] ^ 1, rom[7]]
    r = await ow_txn(h, [0x55] + bad + [0xBE] + [0xFF] * 2)
    assert r[-2:] == [0xFF, 0xFF], r
    assert dev.resets == 5, dev.resets
    assert not dev.errors, dev.errors[:5]
    dut._log.info(f'1-Wire master lows (kind, us): {sorted(dev.lows_us)}, slot periods {dev.periods}, '
                  f'reset recovery {dev.recovery}')
    # the firmware's documented timing (docs/PROTOCOLS.md), exact to the 1 us tick, on top of the
    # datasheet windows above: reset 482 us low, first slot 491 us after release, 6 / 60 us slot
    # lows, 70 us slots inside a byte
    assert dev.lows_us == {('reset', 482), ('w0', 60), ('w1', 6)}, dev.lows_us
    assert dev.periods == {70} and dev.recovery == {491}, (dev.periods, dev.recovery)


@cocotb.test(timeout_time=40, timeout_unit="ms")
async def test_onewire_sample_points(dut):
    """Pins the master's two sample instants with a slave that answers at the edge of them:
    a read-0 held 14 us must read as 0 and one held 12 us as 1 (sample at 13 us); a presence pulse
    ending 71 us after release is seen and one ending 69 us after release is not (sample at 70)."""
    h = await ow_setup(dut)
    dev = OneWireSlave(dut, OW_PIN, [0x01, 0x55, 0xAA, 0x0F, 0xF0, 0x81, 0x7E])  # family 0x01 = DS2401
    cocotb.start_soon(dev.run())
    for hold, want in ((14, dev.rom[:2]), (12, [0xFF, 0xFF])):
        dev.hold_us = hold
        r = await ow_txn(h, [0x33, 0xFF, 0xFF])
        assert r[0] == 0x00 and r[2:] == want, (hold, r)
    dev.hold_us = 15
    for start, length, want in ((15, 56, 0x00), (15, 54, 0x80)):
        dev.pres_start_us, dev.pres_len_us = start, length
        r = await ow_txn(h, [0xCC])
        assert r == [want, 0xCC], (start + length, r)
    assert not [e for e in dev.errors if 'recovery' in e], dev.errors


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def test_onewire_no_device(dut):
    """No slave on the bus: presence status 0x80, read bytes come back as 0xFF (line pulled up)."""
    h = await ow_setup(dut)
    r = await ow_txn(h, [0x33, 0xFF])
    assert r == [0x80, 0x33, 0xFF], r


# ---------------------------------------------------------------- PS/2 (device -> host)
# Far-end model: a PS/2 host (IBM PS/2 Technical Reference / the usual Chapweske timing summary):
# samples DATA on each CLK falling edge; a frame is start 0, 8 data LSB first, odd parity, stop 1.
# Checked: CLK 10-16.7 kHz, CLK high and low 30-50 us inside a frame, DATA changes only while CLK
# is high and >= 5 us away from both CLK edges, parity and framing.
PS2_CLK, PS2_DATA = 6, 7


class Ps2Host:
    def __init__(self, dut):
        self.dut = dut
        self.bytes, self.errors = [], []
        self.highs, self.lows = set(), set()

    def lines(self):
        v = bus(self.dut)
        return (v >> PS2_CLK) & 1, (v >> PS2_DATA) & 1

    async def run(self):
        cyc = 0
        pclk, pdat = self.lines()
        t_clk = 0                 # cycle of the last CLK edge
        t_dat = -10**9            # cycle of the last DATA change
        bits = []
        while True:
            await RisingEdge(self.dut.clk)
            cyc += 1
            clk, dat = self.lines()
            us = lambda c: c * CLK_NS / 1000.0
            if dat != pdat:
                if not clk:
                    self.errors.append(f'DATA changed while CLK low (bit {len(bits)})')
                elif us(cyc - t_clk) < 5:
                    self.errors.append(f'DATA changed {us(cyc - t_clk):.1f} us after CLK rose')
                t_dat = cyc
            if clk != pclk:
                ph = us(cyc - t_clk)
                if bits or (clk and getattr(self, 'tail', False)):   # in a frame, or the low after its stop bit
                    self.tail = False
                    (self.highs if pclk else self.lows).add(round(ph))
                    if not 30 <= ph <= 50:
                        self.errors.append(f'CLK {"high" if pclk else "low"} {ph:.1f} us not in 30-50')
                if not clk:       # falling edge: sample
                    if us(cyc - t_dat) < 5:
                        self.errors.append(f'DATA set only {us(cyc - t_dat):.1f} us before CLK fell')
                    bits.append(dat)
                    if len(bits) == 11:
                        b = sum(v << i for i, v in enumerate(bits[1:9]))
                        if bits[0] != 0 or bits[10] != 1:
                            self.errors.append(f'framing {bits}')
                        if (sum(bits[1:9]) + bits[9]) % 2 != 1:
                            self.errors.append(f'parity {bits}')
                        self.bytes.append(b)
                        bits = []
                        self.tail = True  # the CLK low after the stop bit is checked too
                t_clk = cyc
            pclk, pdat = clk, dat


async def ps2_setup(dut, env='PS2_FW', default='ps2_device.pe'):
    cocotb.start_soon(Clock(dut.clk, CLK_PS, unit='ps').start())
    h = await setup(dut, None, 0, clock=False)
    from test import fw
    await h.load(halt_fill(fw(os.environ.get(env, default))))
    await h.clkdiv(479)              # 48 MHz / 480 = 10 us tick
    await h.ctrl(run=1)
    return h


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def test_ps2_device_scancodes(dut):
    """Keyboard scancodes (make 'A', break 'A', extended right-arrow) plus 0x00/0xFF and random bytes."""
    await ps2_scancodes(dut, await ps2_setup(dut))


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def test_ps2_bidir_device_to_host(dut):
    """The same device -> host scancode workload (odd and even parity, timing) on the bidirectional
    firmware, so its transmit path is checked as strictly as ps2_device.pe."""
    await ps2_scancodes(dut, await ps2_setup(dut, 'PS2B_FW', 'ps2_device_bidir.pe'))


async def ps2_scancodes(dut, h):
    host = Ps2Host(dut)
    cocotb.start_soon(host.run())
    data = [0x1C, 0xF0, 0x1C, 0xE0, 0x74, 0xE0, 0xF0, 0x74, 0x00, 0xFF] + \
           [random.Random(2).randrange(256) for _ in range(6)]
    for b in data:
        while (await h.status()) & ST_TX_FULL:
            await ClockCycles(dut.clk, 2000)
        await h.push([b])
    for _ in range(200):
        if len(host.bytes) == len(data):
            break
        await ClockCycles(dut.clk, round(100_000 / CLK_NS))
    assert not host.errors, host.errors[:5]
    assert host.bytes == data, (host.bytes, data)
    assert host.highs == {40} and host.lows == {40}, (host.highs, host.lows)
    dut._log.info(f'PS/2 CLK high {host.highs} us, low {host.lows} us')


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def test_ps2_device_host_inhibit(dut):
    """While the host holds CLK low (inhibit) the device must not start a frame or touch DATA;
    after the host releases CLK the queued byte goes out intact."""
    await ps2_inhibit(dut, await ps2_setup(dut))


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def test_ps2_bidir_host_inhibit(dut):
    """Host inhibit on the bidirectional firmware (CLK low, DATA released: no request-to-send)."""
    await ps2_inhibit(dut, await ps2_setup(dut, 'PS2B_FW', 'ps2_device_bidir.pe'))


async def ps2_inhibit(dut, h):
    host = Ps2Host(dut)
    set_ext(dut, PS2_CLK, 0)                      # host inhibits
    await ClockCycles(dut.clk, 100)
    cocotb.start_soon(host.run())
    await h.push([0x5A])
    for _ in range(round(1_000_000 / CLK_NS) // 1000):         # 1 ms of inhibit
        await ClockCycles(dut.clk, 1000)
        assert (bus(dut) >> PS2_DATA) & 1 == 1, 'DATA driven during inhibit'
    assert host.bytes == []
    set_ext(dut, PS2_CLK, 1)                      # release
    await ClockCycles(dut.clk, round(1_500_000 / CLK_NS))
    assert host.bytes == [0x5A] and not host.errors, (host.bytes, host.errors[:3])


# ---------------------------------------------------------------- PS/2 host -> device
# Host side of a host-to-device transfer, from the PS/2 protocol description (IBM PS/2 Hardware
# Interface Technical Reference; A. Chapweske, "The PS/2 Mouse/Keyboard Protocol"): the host
# inhibits (CLK low >= 100 us), pulls DATA low (request-to-send), releases CLK, then sets each bit
# while CLK is low, after every falling edge the device generates: 8 data bits LSB first, odd
# parity, stop (DATA released). The device then pulls DATA low (ACK) and generates one more clock.
# Checked on every clock: CLK phases 30-50 us, the device starts clocking within 15 ms, the device
# never drives DATA from the request-to-send until it has seen the stop bit (rising edge after the
# 10th falling edge), the ACK is low at the 11th falling edge, and both lines are released after.
class Ps2HostSender:
    def __init__(self, dut):
        self.dut = dut
        self.errors, self.highs, self.lows = [], set(), set()
        self.acks = 0

    def lines(self):
        v = bus(self.dut)
        return (v >> PS2_CLK) & 1, (v >> PS2_DATA) & 1

    def dev_drives(self, pin):
        return (int(self.dut.uio_oe.value) >> pin) & 1

    async def send(self, byte, parity=None, stop=1, rts_gap_us=10):
        """rts_gap_us: how long the host holds DATA low before it releases CLK (the protocol
        does not bound it; the device must wait for CLK high). stop=0 sends a framing error."""
        dut = self.dut
        us = lambda u: round(u * 1000 / CLK_NS)
        if parity is None:
            parity = 1 - (bin(byte).count('1') & 1)            # odd parity
        bits = [(byte >> i) & 1 for i in range(8)] + [parity, stop]
        set_ext(dut, PS2_CLK, 0)                               # inhibit
        await ClockCycles(dut.clk, us(110))
        set_ext(dut, PS2_DATA, 0)                              # request-to-send (start bit)
        await ClockCycles(dut.clk, us(rts_gap_us))
        set_ext(dut, PS2_CLK, 1)                               # release CLK
        cyc, pclk = 0, 1
        t_edge, falls, rises = 0, 0, 0
        ack_seen = False
        while True:
            await RisingEdge(dut.clk)
            cyc += 1
            clk, dat = self.lines()
            if falls == 0 and cyc > us(15_000):
                self.errors.append('device did not start clocking within 15 ms')
                return False
            if rises < 10 and self.dev_drives(PS2_DATA):
                self.errors.append(f'device drives DATA during the host data phase (rise {rises})')
            if clk != pclk:
                if falls:
                    ph = (cyc - t_edge) * CLK_NS / 1000
                    (self.highs if pclk else self.lows).add(round(ph))
                    if not 30 <= ph <= 50:
                        self.errors.append(f'CLK {"high" if pclk else "low"} {ph:.1f} us not in 30-50')
                t_edge = cyc
                if not clk:
                    falls += 1
                    if falls <= 10:                            # set the next bit while CLK is low
                        await ClockCycles(dut.clk, us(5))
                        cyc += us(5)
                        set_ext(dut, PS2_DATA, bits[falls - 1])
                    elif falls == 11:
                        set_ext(dut, PS2_DATA, 1)              # host releases DATA (matters if stop=0)
                        ack_seen = dat == 0
                        if not ack_seen:
                            self.errors.append('no ACK (DATA not low at the 11th falling edge)')
                    else:
                        self.errors.append(f'extra falling edge {falls}')
                else:
                    rises += 1
                    if rises == 11:
                        break
            pclk = clk
        await ClockCycles(dut.clk, us(100))
        if self.lines() != (1, 1) or self.dev_drives(PS2_CLK) or self.dev_drives(PS2_DATA):
            self.errors.append('lines not released after the ACK')
        self.acks += ack_seen
        return ack_seen


async def ps2_pop2(h):
    out = []
    for _ in range(2):
        for _ in range(100):
            if not (await h.status()) & ST_RX_EMPTY:
                break
        out.append(await h.pop())
    return out


@cocotb.test(timeout_time=80, timeout_unit="ms")
async def test_ps2_host_to_device_commands(dut):
    """Keyboard commands from the host (reset 0xFF, set LEDs 0xED 0x07, scan-code set 0xF0 0x02,
    echo 0xEE, 0x00, random bytes): each one ACKed, data byte and the sampled parity/stop bits
    reach the host MCU; one command with a wrong parity bit and one with a wrong stop bit are
    reported as such. Half the commands hold DATA low for 100 us before releasing CLK, so the
    device must wait for CLK high, not just DATA low, before it clocks."""
    h = await ps2_setup(dut, 'PS2B_FW', 'ps2_device_bidir.pe')
    host = Ps2HostSender(dut)
    cmds = [0xFF, 0xED, 0x07, 0xF0, 0x02, 0xEE, 0x00] + [random.Random(5).randrange(256) for _ in range(4)]
    for i, c in enumerate(cmds):
        assert await host.send(c, rts_gap_us=100 if i % 2 else 10), host.errors[:3]
        d, st = await ps2_pop2(h)
        par = 1 - (bin(c).count('1') & 1)
        assert d == c, (hex(d), hex(c))
        assert st >> 6 == (1 << 1) | par, (bin(st), c)        # stop 1, parity as sent
    assert await host.send(0x55, parity=0)                    # wrong parity (0x55 needs 1)
    d, st = await ps2_pop2(h)
    assert d == 0x55 and st >> 6 == 0b10, (hex(d), bin(st))   # host MCU sees parity 0 -> resend
    assert await host.send(0x33, stop=0, rts_gap_us=100)      # framing error: stop bit 0
    d, st = await ps2_pop2(h)
    assert d == 0x33 and st >> 6 == 0b01, (hex(d), bin(st))   # host MCU sees stop 0 -> resend
    assert not host.errors, host.errors[:5]
    assert host.highs == {40} and host.lows == {40}, (host.highs, host.lows)
    dut._log.info(f'PS/2 host->device: {len(cmds) + 2} commands ACKed; CLK high {host.highs} us, low {host.lows} us')


@cocotb.test(timeout_time=80, timeout_unit="ms")
async def test_ps2_bidir_command_then_reply(dut):
    """A keyboard conversation: the host sends 0xFF (reset); the MCU answers 0xFA (ACK) and 0xAA
    (self-test passed) as device -> host frames; then set LEDs 0xED 0x02, answered 0xFA."""
    h = await ps2_setup(dut, 'PS2B_FW', 'ps2_device_bidir.pe')
    for cmd, reply in ((0xFF, [0xFA, 0xAA]), (0xED, [0xFA]), (0x02, [0xFA])):
        sender = Ps2HostSender(dut)
        assert await sender.send(cmd) and not sender.errors, sender.errors[:3]
        assert (await ps2_pop2(h))[0] == cmd
        rx = Ps2Host(dut)
        task = cocotb.start_soon(rx.run())
        await h.push(reply)
        for _ in range(100):
            if len(rx.bytes) == len(reply):
                break
            await ClockCycles(dut.clk, round(100_000 / CLK_NS))
        await ClockCycles(dut.clk, round(200_000 / CLK_NS))
        task.cancel()
        assert rx.bytes == reply and not rx.errors, (rx.bytes, rx.errors[:3])


# ---------------------------------------------------------------- SWD (the chip is the probe)
# Far-end model: an ARM SW-DP + MEM-AP target written from the ARM Debug Interface v5.2
# specification (IHI 0031), not from the firmware:
#   * the target samples SWDIO on SWCLK rising edges and changes it right after a rising edge;
#   * line reset = >= 50 cycles with SWDIO high; JTAG-to-SWD select = 0xE79E (LSB first) between
#     two line resets; after a line reset the first transfer must be a DPIDR read;
#   * packet = request (start, APnDP, RnW, A[2:3], even parity, stop 0, park 1), turnaround,
#     3-bit ACK (OK 001, WAIT 010, FAULT 100, LSB first), then for OK reads 32 data bits + even
#     parity and a turnaround, for writes a turnaround and 32 data bits + parity;
#   * a bad request (parity, stop, park) is a protocol error: the target stays silent (the probe
#     reads ACK 111) until the next line reset;
#   * sticky errors (STICKYERR, WDATAERR) make every access FAULT except DPIDR/CTRL-STAT reads and
#     ABORT writes; a write with bad data parity sets WDATAERR; ABORT clears them;
#   * MEM-AP reads are posted (the data comes back on the next AP read or a DP RDBUFF read).
# Checked on every clock: the probe never drives SWDIO while the target does (no contention), the
# probe changes SWDIO only while SWCLK is low, with >= 100 ns setup before the rising edge, and
# SWCLK high and low phases are >= 100 ns.
SWCLK_PIN, SWDIO_PIN = 0, 1
SWD_DPIDR = 0x2BA01477               # Cortex-M3/M4 SW-DP
SWD_AP_IDR = 0x24770011              # AHB-AP


class SwdLineReset(Exception):
    pass


def swd_even(v):
    return bin(v).count('1') & 1


class SwdTarget:
    def __init__(self, dut):
        self.dut = dut
        self.errors, self.log = [], []
        self.drive = None                    # bit the target drives on SWDIO, or None
        self.state = 'dormant'               # dormant -> (select) -> reset -> idle/active
        self.need_id = True
        self.ctrl = 0
        self.select = 0
        self.rdbuff = 0
        self.csw, self.tar = 0x03000040, 0
        self.mem = {}
        self.wait_n = 0                      # answer WAIT to the next n AP accesses
        self.bad_addr = 0xE00FF000           # a DRW access here is a bus error (STICKYERR)
        self.rises = 0
        self.trn = False                     # this edge is a turnaround: nobody need drive
        self.rel_ok = True                   # line handed back to the probe, no clock since
        self.periods = set()
        self.highs, self.lows = set(), set()

    def _set(self, v):
        self.drive = v
        set_ext(self.dut, SWDIO_PIN, 1 if v is None else v)

    async def watch(self):
        """Electrical / timing checks on every clock."""
        dut = self.dut
        pclk, pdrv = 1, None
        t_edge, t_chg, t_rise = 0, -10**9, None
        cyc = 0
        while True:
            await RisingEdge(dut.clk)
            cyc += 1
            v, oe, out = bus(dut), int(dut.uio_oe.value), int(dut.uio_out.value)
            clk = v & 1
            drv = ((out >> SWDIO_PIN) & 1) if (oe >> SWDIO_PIN) & 1 else None
            ns = lambda c: c * CLK_NS
            if drv is not None and self.drive is not None:
                self.errors.append(f'contention: probe drives SWDIO while the target does (rise {self.rises})')
            if drv != pdrv:
                if clk:
                    self.errors.append(f'probe changed SWDIO while SWCLK high (rise {self.rises})')
                t_chg = cyc
            if clk != pclk:
                ph = ns(cyc - t_edge)
                if self.rises:
                    (self.highs if pclk else self.lows).add(round(ph))
                if ph < 100:
                    self.errors.append(f'SWCLK {"high" if pclk else "low"} {ph:.0f} ns < 100')
                if clk:
                    if drv is not None and ns(cyc - t_chg) < 100:
                        self.errors.append(f'SWDIO setup {ns(cyc - t_chg):.0f} ns < 100')
                    if t_rise is not None and ns(cyc - t_rise) < 2000:
                        self.periods.add(round(ns(cyc - t_rise)))
                    t_rise = cyc
                t_edge = cyc
            pclk, pdrv = clk, drv

    async def rise(self):
        """Wait for the next SWCLK rising edge; return SWDIO as the target samples it. Raises
        SwdLineReset on the 50th consecutive probe-driven 1 (a line reset, whatever the state)."""
        while True:
            await RisingEdge(self.dut.clk)
            v = bus(self.dut)
            if v & 1 and not self._pc:
                self._pc = 1
                self.rises += 1
                b = (v >> SWDIO_PIN) & 1
                oe = (int(self.dut.uio_oe.value) >> SWDIO_PIN) & 1
                if oe:
                    self.rel_ok = False
                elif self.drive is None and not self.trn and not self.rel_ok and self.state != 'error':
                    self.errors.append(f'SWDIO not driven by the probe at rising edge {self.rises}')
                if self.drive is None:
                    self.hist = (self.hist >> 1) | (b << 15)
                    self.ones = self.ones + 1 if b else 0
                    if self.ones == 50:
                        raise SwdLineReset()
                return b
            self._pc = v & 1

    async def turnaround(self):
        self.trn = True
        try:
            return await self.rise()
        finally:
            self.trn = False

    def _sticky(self):
        return self.ctrl & ((1 << 5) | (1 << 7))

    def _access(self, apndp, rnw, a, wdata=None):
        """Returns (ack, rdata) for a read, ack for the decision of a write (applied later)."""
        if self.need_id and not (apndp == 0 and rnw and a == 0):
            return None                                        # not DPIDR after reset: silent
        allowed = apndp == 0 and ((rnw and a in (0, 4)) or (not rnw and a == 0))
        if self._sticky() and not allowed:
            return 'FAULT'
        if apndp:
            if not self.ctrl & (1 << 28):                      # debug domain not powered
                self.ctrl |= 1 << 5
                return 'FAULT'
            if self.wait_n:
                self.wait_n -= 1
                return 'WAIT'
        return 'OK'

    def _ap_addr(self, a):
        return (self.select & 0xF0) | a

    def _read(self, apndp, a):
        if not apndp:
            if a == 0:
                self.need_id = False
                return SWD_DPIDR
            if a == 4:
                c = self.ctrl
                return c | ((c >> 28 & 1) << 29) | ((c >> 30 & 1) << 31)
            if a == 8:
                return self.rdbuff                              # RESEND
            return self.rdbuff                                  # RDBUFF
        r = self.rdbuff                                         # posted
        ad = self._ap_addr(a)
        if ad == 0x00: self.rdbuff = self.csw
        elif ad == 0x04: self.rdbuff = self.tar
        elif ad == 0x0C: self.rdbuff = self._drw(None)
        elif ad == 0xFC: self.rdbuff = SWD_AP_IDR
        else: self.rdbuff = 0
        return r

    def _drw(self, w):
        addr = self.tar & ~3
        r = 0
        if addr == self.bad_addr:
            self.ctrl |= 1 << 5
        elif w is None:
            r = self.mem.get(addr, 0)
        else:
            self.mem[addr] = w
        if (self.csw >> 4) & 3 == 1:
            self.tar = (self.tar + 4) & 0xFFFFFFFF
        return r

    def _write(self, apndp, a, w):
        if not apndp:
            if a == 0:                                          # ABORT
                if w & (1 << 2): self.ctrl &= ~(1 << 5)
                if w & (1 << 3): self.ctrl &= ~(1 << 7)
            elif a == 4:
                self.ctrl = (self.ctrl & ((1 << 5) | (1 << 7))) | (w & 0x50000000)
            elif a == 8:
                self.select = w
            return
        ad = self._ap_addr(a)
        if ad == 0x00: self.csw = w
        elif ad == 0x04: self.tar = w
        elif ad == 0x0C: self._drw(w)

    async def run(self):
        self._pc = bus(self.dut) & 1
        self.ones, self.hist, lr = 0, 0, False
        while True:
            try:
                await self.packets(lr)
            except SwdLineReset:
                self._set(None)
                lr = True
                if self.state != 'dormant':
                    self.state, self.need_id = 'reset', True
                    self.log.append('line reset')

    async def packets(self, lr):
        while True:
            b = await self.rise()
            if self.state == 'dormant':
                if lr and self.hist == 0xE79E:
                    self.state = 'selected'
                    self.log.append('JTAG-to-SWD')
                continue
            if self.state in ('selected', 'error'):
                continue                                        # wait for a line reset
            if self.state == 'reset':
                if b == 0:
                    self.state = 'idle'
                continue
            if b == 0:
                continue                                        # idle cycle
            req = [1] + [await self.rise() for _ in range(7)]  # start bit already seen
            _, apndp, rnw, a2, a3, par, stop, park = req
            if par != (apndp ^ rnw ^ a2 ^ a3) or stop != 0 or park != 1:
                self.state = 'error'                            # silent until a line reset
                self.log.append(('protocol error', req))
                continue
            a = a2 << 2 | a3 << 3
            ack = self._access(apndp, rnw, a)
            if ack is None:                                     # not DPIDR after a line reset
                self.state = 'error'
                self.log.append(('silent', apndp, rnw, a))
                continue
            await self.turnaround()
            code = {'OK': 1, 'WAIT': 2, 'FAULT': 4}[ack]
            for i in range(3):
                self._set((code >> i) & 1)
                await self.rise()
            if ack != 'OK':
                self._set(None)
                self.log.append((ack, apndp, rnw, a))
                await self.turnaround()
                self.rel_ok = True
                continue
            if rnw:
                d = self._read(apndp, a)
                for i in range(32):
                    self._set((d >> i) & 1)
                    await self.rise()
                self._set(swd_even(d))
                await self.rise()
                self._set(None)
                await self.turnaround()
                self.log.append(('R', apndp, a, d))
                self.rel_ok = True                              # may stay released until the
                                                                # probe's next packet
            else:
                self._set(None)
                await self.turnaround()
                bits = [await self.rise() for _ in range(33)]
                w = sum(v << i for i, v in enumerate(bits[:32]))
                if bits[32] != swd_even(w):
                    self.ctrl |= 1 << 7                         # WDATAERR, write dropped
                    self.log.append(('W parity error', apndp, a, w))
                else:
                    self._write(apndp, a, w)
                    self.log.append(('W', apndp, a, w))


class SwdProbe:
    """Host-side driver: what an MCU would run on top of the engine (CMSIS-DAP-like)."""

    def __init__(self, h):
        self.h = h

    # Every wait has a budget well above the longest legal one (a 46-bit read phase is about
    # 1,500 clocks), so a stuck firmware fails in about 1 ms of simulated time.
    BUDGET = 200

    async def _push(self, data):
        for b in data:
            for _ in range(self.BUDGET):
                if not (await self.h.status()) & ST_TX_FULL:
                    break
                await ClockCycles(self.h.dut.clk, 200)
            else:
                raise AssertionError('SWD: TX FIFO stuck full')
            await self.h.push([b])

    async def _pop(self, n):
        got = []
        for _ in range(self.BUDGET):
            if len(got) == n:
                return got
            if not (await self.h.status()) & ST_RX_EMPTY:
                got.append(await self.h.pop())
            else:
                await ClockCycles(self.h.dut.clk, 200)
        raise AssertionError(f'SWD: RX timeout, got {got}')

    async def sync(self):
        """Writes are posted (the host does not wait for the bits): wait until they are out."""
        for _ in range(self.BUDGET):
            if (await self.h.status()) & ST_TX_EMPTY:
                break
            await ClockCycles(self.h.dut.clk, 200)
        else:
            raise AssertionError('SWD: TX FIFO never drained')
        await ClockCycles(self.h.dut.clk, 2000)

    async def raw(self, data):
        await self._push([0x00, len(data) - 1] + list(data))

    async def connect(self):
        await self.raw([0xFF] * 7 + [0x9E, 0xE7] + [0xFF] * 7 + [0x00, 0x00])

    async def xfer(self, apndp, rnw, a, w=0, bad_req=False, bad_data=False):
        a2, a3 = (a >> 2) & 1, (a >> 3) & 1
        par = apndp ^ rnw ^ a2 ^ a3 ^ (1 if bad_req else 0)
        req = 1 | apndp << 1 | rnw << 2 | a2 << 3 | a3 << 4 | par << 5 | 1 << 7
        await self._push([req])
        ack = (await self._pop(1))[0]
        assert ack & 0x1F == 0, f'ACK byte {ack:#x}'
        ack >>= 5
        if ack != 1:
            await self._push([0])
            return ack, None
        if rnw:
            await self._push([1])
            r = await self._pop(5)
            d = r[0] | r[1] << 8 | r[2] << 16 | r[3] << 24
            p = r[4] >> 7
            assert p == swd_even(d), f'read data parity {r}'
            return ack, d
        await self._push([2, w & 0xFF, (w >> 8) & 0xFF, (w >> 16) & 0xFF, w >> 24,
                          swd_even(w) ^ (1 if bad_data else 0)])
        return ack, None


async def swd_setup(dut, div=5):
    cocotb.start_soon(Clock(dut.clk, CLK_PS, unit='ps').start())
    h = await setup(dut, None, 0, clock=False)
    from test import fw
    words = fw(os.environ.get('SWD_FW', 'swd.pe'))
    await h.load(halt_fill(words))
    await h.clkdiv(div)              # 48 MHz / 6 = 8 MHz tick = 125 ns; SWCLK = 5 ticks
    await h.ctrl(run=1)
    tgt = SwdTarget(dut)
    cocotb.start_soon(tgt.watch())
    cocotb.start_soon(tgt.run())
    return h, tgt, SwdProbe(h)


OK, WAIT, FAULT, NOACK = 1, 2, 4, 7


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def test_swd_connect_and_memory(dut):
    """Line reset + JTAG-to-SWD, DPIDR, power-up, AP IDR, then write 4 words of target RAM through
    the MEM-AP (auto-increment) and read them back (posted reads + RDBUFF)."""
    h, tgt, p = await swd_setup(dut)
    await p.connect()
    assert await p.xfer(0, 1, 0x0) == (OK, SWD_DPIDR)
    assert await p.xfer(0, 0, 0x0, 0x1E) == (OK, None)               # ABORT: clear sticky flags
    assert await p.xfer(0, 0, 0x4, 0x50000000) == (OK, None)         # CSYSPWRUPREQ | CDBGPWRUPREQ
    ack, cs = await p.xfer(0, 1, 0x4)
    assert ack == OK and cs & 0xF0000000 == 0xF0000000, hex(cs)
    assert await p.xfer(0, 0, 0x8, 0xF0) == (OK, None)               # SELECT bank 0xF
    assert (await p.xfer(1, 1, 0xC))[0] == OK                        # IDR (posted)
    assert await p.xfer(0, 1, 0xC) == (OK, SWD_AP_IDR)               # RDBUFF
    assert await p.xfer(0, 0, 0x8, 0x00) == (OK, None)
    assert await p.xfer(1, 0, 0x0, 0x23000012) == (OK, None)         # CSW: 32-bit, auto-increment
    words = [0xDEADBEEF, 0x00000000, 0xFFFFFFFF, 0x12345678]
    assert await p.xfer(1, 0, 0x4, 0x20000000) == (OK, None)         # TAR
    for w in words:
        assert await p.xfer(1, 0, 0xC, w) == (OK, None)              # DRW
    await p.sync()
    assert all(tgt.mem.get(0x20000000 + 4 * i) == w for i, w in enumerate(words)), tgt.mem
    assert await p.xfer(1, 0, 0x4, 0x20000000) == (OK, None)
    got = []
    for i in range(4):
        ack, d = await p.xfer(1, 1, 0xC)
        assert ack == OK
        if i:
            got.append(d)
    got.append((await p.xfer(0, 1, 0xC))[1])                         # last one from RDBUFF
    assert got == words, [hex(g) for g in got]
    assert not tgt.errors, tgt.errors[:5]
    # documented timing: 5-tick bits (625 ns, 1.6 MHz) inside a byte, SWCLK low exactly 2 ticks
    # (250 ns) on every bit; byte/phase boundaries only stretch SWCLK high (allowed: SWD is static)
    assert min(tgt.periods) == 625 and tgt.lows == {250} and min(tgt.highs) == 375, \
        (tgt.periods, tgt.lows, tgt.highs)
    dut._log.info(f'SWD SWCLK periods {sorted(tgt.periods)} ns, lows {sorted(tgt.lows)} ns, '
                  f'highs {sorted(tgt.highs)} ns, {tgt.rises} rising edges')


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def test_swd_wait_fault_protocol_error(dut):
    """WAIT (retry), FAULT after a write with bad data parity (WDATAERR, cleared by ABORT), sticky
    bus error, a request with bad parity (silent target, ACK reads 111) and recovery by line reset."""
    h, tgt, p = await swd_setup(dut)
    await p.connect()
    assert await p.xfer(0, 0, 0x4, 0x50000000) == (NOACK, None)      # first access must be DPIDR
    assert await p.xfer(0, 1, 0x0) == (NOACK, None)                  # locked out until line reset
    await p.raw([0xFF] * 7 + [0x00])
    assert await p.xfer(0, 1, 0x0) == (OK, SWD_DPIDR)
    assert await p.xfer(1, 0, 0x4, 0x20000000) == (FAULT, None)      # AP before power-up
    ack, cs = await p.xfer(0, 1, 0x4)
    assert ack == OK and cs & (1 << 5), hex(cs)                      # STICKYERR
    assert await p.xfer(0, 0, 0x0, 0x04) == (OK, None)               # ABORT STKERRCLR
    assert await p.xfer(0, 0, 0x4, 0x50000000) == (OK, None)
    tgt.wait_n = 2
    assert await p.xfer(1, 0, 0x4, 0x20000040) == (WAIT, None)
    assert await p.xfer(1, 0, 0x4, 0x20000040) == (WAIT, None)
    assert await p.xfer(1, 0, 0x4, 0x20000040) == (OK, None)         # retry succeeds
    await p.sync()
    assert tgt.tar == 0x20000040
    assert await p.xfer(1, 0, 0xC, 0xCAFEF00D, bad_data=True) == (OK, None)
    await p.sync()
    assert 0x20000040 not in tgt.mem, 'write with bad parity must be dropped'
    assert await p.xfer(1, 0, 0xC, 0x11111111) == (FAULT, None)      # WDATAERR is sticky
    ack, cs = await p.xfer(0, 1, 0x4)
    assert ack == OK and cs & (1 << 7), hex(cs)
    assert await p.xfer(0, 0, 0x0, 0x08) == (OK, None)               # ABORT WDERRCLR
    assert await p.xfer(1, 0, 0xC, 0x11111111) == (OK, None)
    await p.sync()
    assert tgt.mem[0x20000040] == 0x11111111
    assert await p.xfer(1, 0, 0x4, tgt.bad_addr) == (OK, None)       # bus error -> STICKYERR
    assert await p.xfer(1, 1, 0xC) == (OK, 0)                        # posted: error shows later
    assert await p.xfer(1, 1, 0xC) == (FAULT, None)
    assert await p.xfer(0, 0, 0x0, 0x04) == (OK, None)
    assert await p.xfer(0, 1, 0x0, bad_req=True) == (NOACK, None)    # protocol error
    assert await p.xfer(0, 1, 0x0) == (NOACK, None)                  # still locked out
    await p.raw([0xFF] * 7 + [0x00])                                 # line reset + idle
    assert await p.xfer(0, 1, 0x0) == (OK, SWD_DPIDR)
    assert not tgt.errors, tgt.errors[:5]


# ---------------------------------------------------------------- JTAG (the chip is the probe)
# Far-end model: an IEEE 1149.1 TAP written from the standard, not from the firmware: the 16-state
# TAP controller advanced by TMS on every TCK rising edge; TDI shifted in on rising edges in
# Shift-IR / Shift-DR; TDO changes on falling edges and is driven only in Shift-IR / Shift-DR
# (released, i.e. pulled up, otherwise). IR is 4 bits, Capture-IR loads 0b0001 (the mandatory
# '01' in the LSBs); instructions: IDCODE 0b1110 (selected by Test-Logic-Reset, 32-bit ID),
# BYPASS 0b1111 (1 bit, captures 0), USER 0b1010 (a 32-bit register: Capture-DR loads it,
# Update-DR stores what was shifted in). Checked on every clock: TMS/TDI change only while TCK is
# low, with >= 100 ns setup before and >= 100 ns hold after each rising edge, TCK phases >= 100 ns,
# the probe drives TMS and TDI at every rising edge, and it never drives TDO.
TCK_PIN, TMS_PIN, TDI_PIN, TDO_PIN = 0, 1, 2, 3
JTAG_IDCODE = 0x4BA00477               # ARM JTAG-DP
TAP_NEXT = {   # state: (next if TMS=0, next if TMS=1)
    'TLR': ('RTI', 'TLR'), 'RTI': ('RTI', 'SDS'),
    'SDS': ('CDR', 'SIS'), 'CDR': ('SDR', 'E1D'), 'SDR': ('SDR', 'E1D'), 'E1D': ('PDR', 'UDR'),
    'PDR': ('PDR', 'E2D'), 'E2D': ('SDR', 'UDR'), 'UDR': ('RTI', 'SDS'),
    'SIS': ('CIR', 'TLR'), 'CIR': ('SIR', 'E1I'), 'SIR': ('SIR', 'E1I'), 'E1I': ('PIR', 'UIR'),
    'PIR': ('PIR', 'E2I'), 'E2I': ('SIR', 'UIR'), 'UIR': ('RTI', 'SDS'),
}


class JtagTap:
    IR_LEN = 4
    IDCODE, BYPASS, USER = 0b1110, 0b1111, 0b1010

    def __init__(self, dut):
        self.dut = dut
        self.state = 'TLR'
        self.ir, self.ir_sh = self.IDCODE, 0
        self.dr_sh, self.dr_len = 0, 32
        self.user = 0x0BADF00D
        self.errors, self.states = [], []
        self.rises = 0
        self.periods, self.highs, self.lows = set(), set(), set()
        self.tdo = None
        set_ext(dut, TDO_PIN, 1)

    def _capture_dr(self):
        if self.ir == self.IDCODE:
            return JTAG_IDCODE, 32
        if self.ir == self.USER:
            return self.user, 32
        return 0, 1                                    # BYPASS (and any other code)

    def _rise(self, tms, tdi):
        st = self.state
        if st == 'SIR':
            self.ir_sh = (self.ir_sh >> 1) | (tdi << (self.IR_LEN - 1))
        elif st == 'SDR':
            self.dr_sh = (self.dr_sh >> 1) | (tdi << (self.dr_len - 1))
        nxt = TAP_NEXT[st][tms]
        if nxt == 'TLR':
            self.ir = self.IDCODE
        elif nxt == 'CIR':
            self.ir_sh = 0b0001
        elif nxt == 'CDR':
            self.dr_sh, self.dr_len = self._capture_dr()
        elif nxt == 'UIR':
            self.ir = self.ir_sh
        elif nxt == 'UDR' and self.ir == self.USER:
            self.user = self.dr_sh
        self.state = nxt
        self.states.append(nxt)

    def _fall(self):
        if self.state == 'SIR':
            self.tdo = self.ir_sh & 1
        elif self.state == 'SDR':
            self.tdo = self.dr_sh & 1
        else:
            self.tdo = None
        set_ext(self.dut, TDO_PIN, 1 if self.tdo is None else self.tdo)

    async def run(self):
        dut = self.dut
        cyc, t_edge, t_rise, t_chg = 0, 0, None, -10**9
        pclk, pdata = 0, None
        while True:
            await RisingEdge(dut.clk)
            cyc += 1
            v, oe = bus(dut), int(dut.uio_oe.value)
            clk = v & 1
            data = (v >> TMS_PIN) & 3                  # TMS, TDI
            ns = lambda c: c * CLK_NS
            if (oe >> TDO_PIN) & 1:
                self.errors.append('probe drives TDO')
            if data != pdata and pdata is not None:
                if clk:
                    self.errors.append(f'TMS/TDI changed while TCK high (rise {self.rises})')
                t_chg = cyc
                if t_rise is not None and ns(cyc - t_rise) < 100:
                    self.errors.append(f'TMS/TDI hold {ns(cyc - t_rise):.0f} ns < 100')
            if clk != pclk:
                ph = ns(cyc - t_edge)
                if self.rises:
                    (self.highs if pclk else self.lows).add(round(ph))
                if ph < 100:
                    self.errors.append(f'TCK {"high" if pclk else "low"} {ph:.0f} ns < 100')
                if clk:
                    if ns(cyc - t_chg) < 100:
                        self.errors.append(f'TMS/TDI setup {ns(cyc - t_chg):.0f} ns < 100')
                    if t_rise is not None and ns(cyc - t_rise) < 2000:
                        self.periods.add(round(ns(cyc - t_rise)))
                    t_rise = cyc
                    self.rises += 1
                    if ((oe >> TMS_PIN) & 3) != 3:
                        self.errors.append(f'TMS/TDI not driven by the probe at rising edge {self.rises}')
                    self._rise((v >> TMS_PIN) & 1, (v >> TDI_PIN) & 1)
                else:
                    self._fall()
                t_edge = cyc
            pclk, pdata = clk, data


class JtagProbe:
    """Host-side driver: packs (TMS, TDI) pairs 4 per byte and unpacks TDO."""

    def __init__(self, h):
        self.h = h

    async def clock(self, tms_bits, tdi_bits):
        """Clock len(tms_bits) TCK cycles (a multiple of 4: one byte per 4 cycles); returns the
        TDO bit sampled before each rising edge."""
        assert len(tms_bits) == len(tdi_bits) and len(tms_bits) % 4 == 0
        out, tdo = [], []
        for i in range(0, len(tms_bits), 4):
            b = 0
            for k in range(4):
                b |= tdi_bits[i + k] << (2 * k) | tms_bits[i + k] << (2 * k + 1)
            out.append(b)
        todo, got = list(out), []
        for _ in range(200 + 4 * len(out)):          # budget: a stuck firmware fails fast
            if len(got) == len(out):
                break
            st = await self.h.status()
            if todo and not st & ST_TX_FULL:
                await self.h.push([todo.pop(0)])
            elif not st & ST_RX_EMPTY:
                got.append(await self.h.pop())
            else:
                await ClockCycles(self.h.dut.clk, 100)
        assert len(got) == len(out), f'JTAG: RX timeout {got}'
        for r in got:
            tdo += [(r >> (4 + k)) & 1 for k in range(4)]
        return tdo

    async def reset(self):
        await self.clock([1] * 5 + [0] * 3, [0] * 8)               # TLR, then RTI

    async def shift(self, ir, value, n, pad_tail=True):
        """From Run-Test/Idle: shift n bits of value through IR (ir=True) or DR, return to RTI.
        Returns the n bits shifted out (LSB first) as an int."""
        head = [1, 1, 0, 0] if ir else [1, 0, 0]                  # to Shift-IR / Shift-DR
        tms = head + [0] * (n - 1) + [1, 1, 0]                    # last bit with TMS=1, Update, RTI
        tdi = [0] * len(head) + [(value >> i) & 1 for i in range(n)] + [0, 0]
        pad = (-len(tms)) % 4
        tms += [0] * pad                                          # extra RTI cycles
        tdi += [0] * pad
        tdo = await self.clock(tms, tdi)
        bits = tdo[len(head):len(head) + n]
        return sum(b << i for i, b in enumerate(bits))


async def jtag_setup(dut, div=5):
    cocotb.start_soon(Clock(dut.clk, CLK_PS, unit='ps').start())
    h = await setup(dut, None, 0, clock=False)
    from test import fw
    words = fw(os.environ.get('JTAG_FW', 'jtag.pe'))
    await h.load(halt_fill(words))
    await h.clkdiv(div)
    await h.ctrl(run=1)
    tap = JtagTap(dut)
    cocotb.start_soon(tap.run())
    return h, tap, JtagProbe(h)


@cocotb.test(timeout_time=10, timeout_unit="ms")
async def test_jtag_idcode_bypass_user(dut):
    """TAP reset; IDCODE read through DR (selected by Test-Logic-Reset); IR capture 0b0001; BYPASS
    delays by exactly one bit; a USER register written and read back; TAP state walk checked."""
    h, tap, p = await jtag_setup(dut)
    await p.reset()
    assert tap.state == 'RTI', tap.state
    assert await p.shift(False, 0, 32) == JTAG_IDCODE
    assert tap.state == 'RTI'
    cap = await p.shift(True, JtagTap.BYPASS, 4)                    # IR capture shows 0b0001
    assert cap == 0b0001 and tap.ir == JtagTap.BYPASS, (cap, tap.ir)
    pat = 0b1011_0010_1110_0001
    got = await p.shift(False, pat, 17)                              # 1-bit bypass register
    assert got == ((pat << 1) & 0x1FFFF), (hex(got), hex(pat))
    await p.shift(True, JtagTap.USER, 4)
    old = await p.shift(False, 0xC0FFEE42, 32)
    assert old == 0x0BADF00D and tap.user == 0xC0FFEE42, (hex(old), hex(tap.user))
    assert await p.shift(False, 0x12345678, 32) == 0xC0FFEE42
    assert tap.user == 0x12345678
    await p.reset()                                                  # TLR selects IDCODE again
    assert tap.ir == JtagTap.IDCODE and await p.shift(False, 0, 32) == JTAG_IDCODE
    assert not tap.errors, tap.errors[:5]
    assert tap.lows and min(tap.periods) == 875 and tap.highs == {250}, (tap.periods, tap.lows, tap.highs)
    dut._log.info(f'JTAG TCK periods {sorted(tap.periods)} ns, highs {sorted(tap.highs)} ns, '
                  f'lows {sorted(tap.lows)} ns, {tap.rises} rising edges')


@cocotb.test(timeout_time=5, timeout_unit="ms")
async def test_jtag_tap_walk(dut):
    """Every TAP state is reached, including Pause-DR/IR and Exit2 paths, and the state after
    each TCK matches the IEEE 1149.1 table (the model applies the table; the test drives a walk
    that must end where the standard says)."""
    h, tap, p = await jtag_setup(dut)
    await p.reset()
    # RTI -> SDS -> CDR -> E1D -> PDR -> PDR -> E2D -> SDR -> E1D -> UDR -> SDS -> SIS -> CIR -> E1I
    #     -> PIR -> E2I -> SIR -> E1I -> UIR -> RTI, then TMS=1 x5 -> TLR, then RTI
    tms = [1, 0, 1, 0, 0, 1, 0, 1, 1, 1, 1, 0, 1, 0, 1, 0, 1, 1, 0, 1, 1, 1, 1, 1, 0, 0, 0, 0]
    await p.clock(tms, [1] * len(tms))
    seen = set(tap.states)
    assert seen == set(TAP_NEXT), set(TAP_NEXT) - seen
    assert tap.state == 'RTI' and not tap.errors, (tap.state, tap.errors[:3])


# ---------------------------------------------------------------- CAN (2.0A, 125 kbit/s)
# ISO 11898-1 base frame: SOF, 11-bit ID, RTR, IDE, r0, DLC, data, CRC-15 (poly 0x4599, checked
# against the catalogue value CRC-15/CAN("123456789") = 0x059E below), CRC delimiter, ACK slot,
# ACK delimiter, 7-bit EOF; bit stuffing after 5 equal bits from SOF to the end of the CRC.
# The bus is wired-AND (dominant 0 wins). The chip drives TXD (P0) into a transceiver; the model
# below is the transceiver plus one more node, and drives RXD (P1) with TXD AND (the node).
CAN_TXD, CAN_RXD = 0, 1
CAN_BIT = 384                       # clocks per bit: 125 kbit/s at 48 MHz (clkdiv 23, 16 ticks)
CAN_SP = 288                        # the model node samples at 75 %


def can_crc15(bits):
    crc = 0
    for b in bits:
        nxt = b ^ ((crc >> 14) & 1)
        crc = (crc << 1) & 0x7FFF
        if nxt:
            crc ^= 0x4599
    return crc


assert can_crc15([(c >> (7 - i)) & 1 for c in b'123456789' for i in range(8)]) == 0x059E


def can_frame(ident, data, rtr=0, bad_crc=False):
    """Unstuffed SOF..CRC bits of a base frame."""
    bits = [0] + [(ident >> (10 - i)) & 1 for i in range(11)] + [rtr, 0, 0]
    bits += [(len(data) >> (3 - i)) & 1 for i in range(4)]
    for d in data:
        bits += [(d >> (7 - i)) & 1 for i in range(8)]
    crc = can_crc15(bits) ^ (1 if bad_crc else 0)
    return bits + [(crc >> (14 - i)) & 1 for i in range(15)]


def can_stuff(bits):
    out, run, last = [], 0, None
    for b in bits:
        out.append(b)
        run = run + 1 if b == last else 1
        last = b
        if run == 5:
            out.append(1 - b)
            last, run = 1 - b, 1
    return out


def can_parse(raw):
    """Destuff raw bus bits that start at SOF. Returns None while incomplete, else a dict with
    the fields, crc_ok and 'end' = raw index of the CRC delimiter."""
    d, run, last, need = [], 0, None, None
    for i, b in enumerate(raw):
        if run == 5:                                   # stuff bit
            if b == last:
                return {'error': 'stuff', 'at': i}
            last, run = b, 1
            continue
        d.append(b)
        run = run + 1 if b == last else 1
        last = b
        if len(d) == 19:
            rtr = d[12]
            dlc = int(''.join(map(str, d[15:19])), 2)
            need = 19 + (0 if rtr else 8 * min(dlc, 8)) + 15
        if need and len(d) == need:
            val = lambda bs: int(''.join(map(str, bs)), 2) if bs else 0
            data = [val(d[19 + 8 * k:27 + 8 * k]) for k in range((need - 34) // 8)]
            return dict(ident=val(d[1:12]), rtr=d[12], dlc=val(d[15:19]), data=data,
                        crc_ok=can_crc15(d[:need - 15]) == val(d[need - 15:need]),
                        end=i + 1 + (1 if run == 5 else 0))
    return None


def can_split(bits):
    """Host side: split the engine's RX stream into frames, mirroring the firmware (a frame
    starts at the first dominant bit, ends at the 7th recessive bit in a row, padded to a byte)."""
    frames, pos = [], 0
    while pos < len(bits):
        try:
            s = bits.index(0, pos)
        except ValueError:
            break
        run, i = 0, s
        while i < len(bits) and run < 7:
            run = run + 1 if bits[i] else 0
            i += 1
        if run < 7:
            break
        frames.append(bits[s:i])
        pos = ((i + 7) // 8) * 8
    return frames


class CanNode:
    """The far end: a transceiver (RXD = TXD AND node) and one more CAN node, which can transmit
    a frame (starting with the chip's SOF, or on its own), arbitrates, and ACKs frames whose
    CRC is correct (when ack=True and it is not the transmitter)."""

    def __init__(self, dut, ack=True):
        self.dut, self.ack = dut, ack
        self.drive = 1
        self.frames, self.errors = [], []
        self.tx, self.tx_start, self.tx_lost_at, self.tx_done = None, None, None, []
        self.chip_edges, self.chip_at_sp = set(), []
        self.state, self.idle_since, self.cyc = 'idle', -10**9, 0
        # Clock mismatch / slow edge (default: none, so the older CAN tests are unchanged): the node's bit
        # time in clocks (float, the chip's is CAN_BIT), where it samples (75 % of its own bit), and how many
        # clocks every recessive (rising) bus edge is late (a slow, RC-limited edge).
        self.bit, self.sp, self.rise_late = CAN_BIT, CAN_SP, 0
        # Late error flag (default: none, 2026-11-30): (e, n) = drive n dominant bits starting at EOF bit e of the next
        # frame, then stay in the frame for an 8-bit recessive error delimiter. A receiver that sees a local form error at
        # EOF bit e-1 starts its error flag at EOF bit e (ISO 11898-1); the transmitter must see it to retransmit.
        self.eof_flag = None
        self._out, self._rise_t = 1, 0
        set_ext(dut, CAN_RXD, 1)

    def send(self, ident, data, start='with_chip'):
        """start='with_chip': start on the chip's SOF (both arbitrate); 'now': start when idle."""
        frame = can_frame(ident, data)
        raw = can_stuff(frame)
        # raw index of the RTR bit (destuffed index 12) = end of the arbitration field
        n, run, last = 0, 0, None
        for i, b in enumerate(raw):
            if run == 5:
                last, run = b, 1
                continue
            if n == 12:
                self.arb_end = i
                break
            n += 1
            run = run + 1 if b == last else 1
            last = b
        self.tx = raw + [1, 1, 1] + [1] * 7           # CRC delim, ACK slot (recessive), ACK delim, EOF
        self.tx_frame = (ident, list(data))
        self.tx_start, self.tx_lost_at = start, None

    async def run(self):
        dut = self.dut
        cyc, prev_chip, sof, raw, info, ack_at = 0, 1, None, [], None, None
        sending = False
        while True:
            await RisingEdge(dut.clk)
            cyc += 1
            chip = bus(dut) >> CAN_TXD & 1
            if self.state == 'idle':
                start = (self.tx is not None and self.tx_start == 'now'
                         and cyc - self.idle_since >= 3 * CAN_BIT)   # 3-bit intermission
                if chip == 0 or start:                 # SOF (hard sync)
                    sof, raw, info, ack_at = cyc, [], None, None
                    sending = self.tx is not None
                    self.state = 'frame'
            if self.state == 'frame':
                k = int((cyc - sof) / self.bit)
                ph = int((cyc - sof) - k * self.bit)
                if chip != prev_chip:
                    self.chip_edges.add(ph)
                if sending and self.tx_lost_at is None and k < len(self.tx):
                    self.drive = self.tx[k]
                elif ack_at is not None and k == ack_at:
                    self.drive = 0
                elif (self.eof_flag and info and 'end' in info
                      and 0 <= k - (info['end'] + 2 + self.eof_flag[0]) < self.eof_flag[1]):
                    self.drive = 0                          # EOF bit e = raw index end + 2 + e
                else:
                    self.drive = 1
            canbus = chip & self.drive
            if self.rise_late:                         # slow rising edge: hold dominant a bit longer
                if canbus and not self._out:
                    if self._rise_t == 0:
                        self._rise_t = cyc + self.rise_late
                    if cyc < self._rise_t:
                        canbus = 0
                    else:
                        self._rise_t = 0
                else:
                    self._rise_t = 0
                self._out = canbus
            if canbus != (getattr(dut, '_ext_shadow', 0xFF) >> CAN_RXD & 1):
                set_ext(dut, CAN_RXD, canbus)
            if self.state == 'frame' and ph == self.sp:
                raw.append(canbus)
                self.chip_at_sp.append(chip)
                if sending and self.tx_lost_at is None and k < len(self.tx) and self.tx[k] != canbus:
                    if self.tx[k] == 1 and k <= self.arb_end:
                        self.tx_lost_at = k                # lost arbitration: become a receiver
                    elif k != len(self.tx) - 9:            # (a dominant ACK slot is expected)
                        self.errors.append(f'node: bit error at raw bit {k}')
                if info is None:
                    info = can_parse(raw)
                    if info and 'error' in info:
                        self.errors.append(f'node: stuff error at raw bit {info["at"]}')
                        self.state, self.idle_since = 'idle', cyc
                        continue
                    if info and self.ack and info['crc_ok'] and not (sending and self.tx_lost_at is None):
                        ack_at = info['end'] + 1
                stop = info['end'] + 10 if info and 'end' in info else None   # CRC delim, ACK, ACK delim, EOF
                if stop is not None and self.eof_flag:
                    stop = max(stop, info['end'] + 2 + sum(self.eof_flag) + 8)   # + error delimiter
                if info and len(raw) == stop:
                    info['acked'] = raw[info['end'] + 1] == 0
                    info['raw'] = list(raw)
                    self.frames.append(info)
                    if sending:
                        self.tx_done.append(self.tx_lost_at)
                        self.tx = None
                    sending = False
                    self.state, self.idle_since, self.drive = 'idle', cyc, 1
                    self.eof_flag = None
            prev_chip = chip


def can_stream(ident, data, **kw):
    """Host side: the TX FIFO stream (SOF..CRC delimiter, stuffed, front-padded with 1s)."""
    bits = can_stuff(can_frame(ident, data, **kw)) + [1]
    pad = (-len(bits)) % 8
    bits = [1] * pad + bits
    return pad, bits, [int(''.join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]


def bytes_to_bits(bs):
    return [(b >> (7 - i)) & 1 for b in bs for i in range(8)]


async def can_setup(dut, fwname, ack=True, env=None):
    cocotb.start_soon(Clock(dut.clk, CLK_PS, unit='ps').start())
    h = await setup(dut, None, 0, clock=False)
    from test import fw
    await h.load(halt_fill(fw(os.environ.get(env, fwname) if env else fwname)))
    await h.clkdiv(23)
    node = CanNode(dut, ack=ack)
    cocotb.start_soon(node.run())
    return h, node


async def can_tx(h, ident, data, **kw):
    """Send one frame with can_tx.pe (the engine halts after the end of frame). Returns
    (sent bits, readback bits, status)."""
    await h.ctrl(run=1, rst=1)                         # soft reset: fresh FIFOs, flag, pc
    await h.ctrl(run=1)
    pad, bits, stream = can_stream(ident, data, **kw)
    todo, got = [len(stream) - 1] + stream, []
    for _ in range(20000):
        st = await h.status()
        if todo and not st & ST_TX_FULL:
            await h.push([todo.pop(0)])
        elif not st & ST_RX_EMPTY:
            got.append(await h.pop())
        elif st & ST_HALT:
            break
        else:
            await ClockCycles(h.dut.clk, 200)
    else:
        assert False, f'CAN TX: no end of frame, got {len(got)} bytes'
    await ClockCycles(h.dut.clk, 12 * CAN_BIT)          # rest of EOF + intermission
    return pad, bits, bytes_to_bits(got), st


@cocotb.test(timeout_time=40, timeout_unit="ms")
async def test_can_tx_ack_and_crc(dut):
    """can_tx.pe: frames go out bit-exact at 125 kbit/s, the node decodes them (ID, DLC, data,
    CRC-15) and ACKs; the ACK slot is read back. A frame with a wrong CRC is not ACKed, and the
    engine reports that."""
    h, node = await can_setup(dut, 'can_tx.pe', env='CAN_TX_FW')
    cases = [(0x123, [0xDE, 0xAD, 0xBE, 0xEF], False), (0x000, [0x00] * 8, False),
             (0x7F0, [], False), (0x198, [], False), (0x456, [0x55, 0xAA], True)]
    # (0x198, no data: 48 bits, no front padding, so the first bit sent is SOF itself)
    for ident, data, bad in cases:
        pad, bits, rb, st = await can_tx(h, ident, data, bad_crc=bad)
        f = node.frames[-1]
        assert not st & ST_FLAG, f'{ident:#x}: FLAG (lost) set'
        assert (f['ident'], f['data'], f['crc_ok']) == (ident, data, not bad), (f, ident, data)
        assert rb[:len(bits)] == bits, f'{ident:#x}: readback differs from the sent stream'
        ack = rb[len(bits)]                              # bit 7 of the byte after the stream
        assert ack == (1 if bad else 0) and f['acked'] == (not bad), (ident, ack, f['acked'])
        # after the stream: ACK slot, then recessive (ACK delimiter, EOF; padded with 1s). ACKed: 2 bytes (the engine
        # reads through EOF bit 7, 2026-12-01); not ACKed: 1 byte (ends 7 recessive bits after the ACK slot)
        assert len(rb) == len(bits) + (8 if bad else 16), (len(rb), len(bits))
        assert rb[len(bits):] == can_eof_readback([ack] + [1] * 20), rb[len(bits):]
        dut._log.info(f'CAN TX id {ident:#05x} dlc {len(data)}: {len(bits) - pad} bits, '
                      f'{"NOT " if bad else ""}ACKed, crc_ok {f["crc_ok"]}')
    assert node.chip_edges == {0}, f'TXD edges off the bit grid: {sorted(node.chip_edges)}'
    assert not node.errors, node.errors[:5]


@cocotb.test(timeout_time=40, timeout_unit="ms")
async def test_can_tx_arbitration(dut):
    """Two nodes start together. Lower ID wins (dominant 0 overwrites recessive 1): the chip loses
    to 0x122, stops driving, sets FLAG and receives the winner's frame intact; then the chip
    (0x100) beats the node (0x200) at ID bit 1; the node becomes a receiver and ACKs the chip's frame.
    Last, the chip loses on bit 8 of a stream byte (the other copy of the check) and receives an
    8-byte winner frame."""
    h, node = await can_setup(dut, 'can_tx.pe', env='CAN_TX_FW')
    # 1) chip 0x123 vs node 0x122: they differ in the last ID bit (chip 1, node 0)
    node.send(0x122, [0x11, 0x22, 0x33])
    pad, bits, rb, st = await can_tx(h, 0x123, [0xCA, 0xFE])
    assert st & ST_FLAG, 'FLAG (arbitration lost) not set'
    assert node.tx_done == [None], f'node lost? {node.tx_done}'
    f = node.frames[-1]
    assert (f['ident'], f['data'], f['crc_ok']) == (0x122, [0x11, 0x22, 0x33], True), f
    lost = next(i for i, (a, b) in enumerate(zip(bits, rb)) if a != b)
    assert lost == pad + 11 and bits[lost] == 1 and rb[lost] == 0, (lost, pad)  # ID bit 10
    sof = pad
    after = node.chip_at_sp[lost - sof + 1:]
    assert after and all(after), 'chip drove TXD dominant after losing arbitration'
    frames = can_split(rb)
    assert len(frames) == 1, len(frames)
    rx = can_parse(frames[0])
    assert (rx['ident'], rx['data'], rx['crc_ok']) == (0x122, [0x11, 0x22, 0x33], True), rx
    assert len(rb) == can_lost_readback_len(rb, lost)[0], len(rb)
    dut._log.info(f'CAN arbitration: chip 0x123 lost at ID bit 10 (bus bit {lost - pad}), '
                  f'received the winner 0x122 from the readback stream')
    # 2) chip 0x100 vs node 0x200: the node loses at ID bit 1 (raw bit 2) and ACKs the chip's frame
    node.send(0x200, [0x99])
    pad, bits, rb, st = await can_tx(h, 0x100, [0x01, 0x02, 0x03, 0x04, 0x05])
    assert not st & ST_FLAG, 'chip should win'
    assert node.tx_done[-1] == 2, f'node should lose at raw bit 2 (ID bit 1), got {node.tx_done}'
    f = node.frames[-1]
    assert (f['ident'], f['data'], f['crc_ok'], f['acked']) == (0x100, [1, 2, 3, 4, 5], True, True), f
    assert rb[:len(bits)] == bits and rb[len(bits):] == [0] + [1] * 15, rb[len(bits):]
    # 3) chip 0x2A5 vs node 0x2A4 (8 data bytes): the chip loses on the LAST bit of a stream byte
    #    (stream bit 15: the bit-8 copy of the check), then receives a long winner frame
    node.send(0x2A4, [0x11, 0x22, 0x33, 0x44, 0x55, 0x66, 0x77, 0x88])
    pad, bits, rb, st = await can_tx(h, 0x2A5, [0x42])
    lost = next(i for i, (a, b) in enumerate(zip(bits, rb)) if a != b)
    assert lost == 15 and bits[lost] == 1 and rb[lost] == 0 and st & ST_FLAG, (lost, pad, hex(st))
    after = node.chip_at_sp[-(len(node.frames[-1]['raw'])) + lost - pad + 1:]
    assert after and all(after), 'chip drove TXD dominant after losing arbitration (bit 8)'
    frames = can_split(rb)
    rx = can_parse(frames[0])
    assert len(frames) == 1 and (rx['ident'], rx['data'], rx['crc_ok']) == \
        (0x2A4, [0x11, 0x22, 0x33, 0x44, 0x55, 0x66, 0x77, 0x88], True), rx
    assert len(rb) == can_lost_readback_len(rb, lost)[0], len(rb)
    assert node.tx_done[-1] is None and node.frames[-1]['ident'] == 0x2A4
    assert node.chip_edges == {0}, sorted(node.chip_edges)
    assert not node.errors, node.errors[:5]


@cocotb.test(timeout_time=40, timeout_unit="ms")
async def test_can_rx_listen_only(dut):
    """can_rx.pe: the node sends frames back to back (3-bit intermission); the engine never
    drives a pin and the host recovers every frame (destuff, parse, CRC-15) from the raw stream."""
    h, node = await can_setup(dut, 'can_rx.pe', ack=False, env='CAN_RX_FW')
    await h.ctrl(run=1)
    sent = [(0x123, [0xDE, 0xAD, 0xBE, 0xEF]), (0x000, [0x00] * 8), (0x7FF, [0xFF]),
            (0x555, [])]
    got, oe_seen = [], 0
    for ident, data in sent:
        node.send(ident, data, start='now')
        for _ in range(4000):
            oe_seen |= int(dut.uio_oe.value)
            st = await h.status()
            if not st & ST_RX_EMPTY:
                got.append(await h.pop())
            elif node.tx is None:
                break
            else:
                await ClockCycles(dut.clk, 200)
    for _ in range(20):
        if (await h.status()) & ST_RX_EMPTY:
            await ClockCycles(dut.clk, 400)
            continue
        got.append(await h.pop())
    assert oe_seen == 0, f'listen-only engine drove uio_oe {oe_seen:#x}'
    bits = bytes_to_bits(got)
    split = can_split(bits)
    assert bits[0] == 0, 'bytes before the first SOF (the receiver did not wait for SOF)'
    assert sum((len(f) + 7) // 8 for f in split) == len(got), 'stray bytes between frames'
    frames = [can_parse(f) for f in split]
    rx = [(f['ident'], f['data']) for f in frames if f and f.get('crc_ok')]
    assert rx == sent, (rx, sent)
    assert [f['crc_ok'] for f in frames] == [True] * 4
    dut._log.info(f'CAN RX listen-only: {len(frames)} frames, {len(got)} bytes, all CRC-15 OK')


# (node bit time as a ratio of the chip's, rising-edge delay in clocks, [(id, data)...])
# Chip sample point = 75 % of 16 ticks; frames are hard-synchronised on SOF only (no resync), so the
# window is 25 % of a bit on the node-FAST side and 75 % on the node-SLOW side, spread over the frame length
# (measured for these ~50-60-bit frames: golden tolerates -0.4 % .. +1.7 %; a +1-tick sample point fails at -0.4 %,
# a -1-tick one at +1.7 %).
CAN_MM_SHORT = [(0x123, []), (0x555, [0xA5]), (0x7F0, [0x00])]
CAN_MM_CASES = [(1.0000, 0, CAN_MM_SHORT),            # control
                (0.9960, 0, CAN_MM_SHORT),            # node 0.4 % fast (kills a sample point 1 tick late)
                (1.0170, 0, CAN_MM_SHORT),            # node 1.7 % slow (kills a sample point 1 tick early)
                (1.0000, 96, CAN_MM_SHORT),           # every recessive edge 96 clocks (25 % bit, 4 ticks) late
                (1.0030, 48, CAN_MM_SHORT)]           # slow clock and slow edges together


async def can_rx_mismatch(h, node, bit_ratio, rise_late, sent):
    """Node transmits `sent` back to back at bit_ratio x the chip's bit time with late rising edges;
    returns the frames the host recovers from the chip's RX stream (listen-only firmware)."""
    node.bit, node.sp, node.rise_late = CAN_BIT * bit_ratio, int(0.75 * CAN_BIT * bit_ratio), rise_late
    got = []
    for ident, data in sent:
        node.send(ident, data, start='now')
        for _ in range(4000):
            st = await h.status()
            if not st & ST_RX_EMPTY:
                got.append(await h.pop())
            elif node.tx is None:
                break
            else:
                await ClockCycles(h.dut.clk, 200)
    for _ in range(20):
        if (await h.status()) & ST_RX_EMPTY:
            await ClockCycles(h.dut.clk, 400)
            continue
        got.append(await h.pop())
    frames = [can_parse(f) for f in can_split(bytes_to_bits(got))]
    return [(f['ident'], f['data']) for f in frames if f and f.get('crc_ok')], len(frames)


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def test_can_rx_clock_mismatch(dut):
    """can_rx.pe samples at 75 % of the bit (tick 12 of 16 after the SOF edge). Here the far node's clock
    is off by a fraction of a percent and/or every recessive edge is up to 25 % of a bit late; the chip must
    still recover every frame with a good CRC-15 (the 75 % sample point is checked in simulation, not only in
    fw_can_rx.sby). The two outer cases sit just inside the golden firmware's window, so a sample
    point one tick (24 clocks) early or late fails them (see docs/PROTOCOLS.md)."""
    import json
    cases = json.loads(os.environ['CAN_MM_JSON']) if os.environ.get('CAN_MM_JSON') else CAN_MM_CASES
    h, node = await can_setup(dut, 'can_rx.pe', ack=False, env='CAN_RX_FW')
    await h.ctrl(run=1)
    for ratio, late, sent in cases:
        sent = [tuple(x) for x in sent]
        rx, nfr = await can_rx_mismatch(h, node, ratio, late, sent)
        dut._log.info(f'CAN RX mismatch: node bit x{ratio:.4f}, rising edges +{late} clk: '
                      f'{len(rx)}/{len(sent)} frames CRC-OK ({nfr} seen)')
        if not os.environ.get('CAN_MM_SWEEP'):
            assert rx == sent, (ratio, late, rx, sent)
    assert not node.errors, node.errors[:5]


# TX side of the same question (2026-11-29): the chip transmits with can_tx.pe and reads every bit back at
# 75 % (tick 12 of 16). Its sample points that matter against another node's clock are (a) the ACK slot and
# ACK delimiter, read from the node that ACKs, and (b) the winner's frame after a lost arbitration, read in
# the shared RX loop. A node clock that is off, or a slow recessive edge, moves the other node's edges relative
# to the chip's grid, so a sample point one tick early or late fails where the 75 % point still passes.
# Case: (kind, node bit time as a ratio of the chip's, rising-edge delay in clocks, chip (id, data), node (id, data))
#   kind 'ack'   - the node only listens and ACKs (it hard-syncs on the chip's SOF, samples at 75 % of its bit);
#   kind 'lose'  - the node starts with the chip and wins arbitration; the chip must receive its frame intact.
CAN_TXMM_CASES = [
    ('ack', 1.0000, 0, (0x123, [0xDE, 0xAD, 0xBE, 0xEF]), None),     # control
    ('ack', 0.9960, 0, (0x123, [0xDE, 0xAD]), None),                  # ACKer 0.4 % fast: its ACK ends ~3.5 ticks early
    ('ack', 1.0000, 276, (0x123, [0xDE, 0xAD]), None),                # ACK released 276 clk (11.5 ticks, 72 % bit) late
    ('lose', 1.0000, 0, (0x123, [0xCA, 0xFE]), (0x122, [0x11, 0x22, 0x33])),   # control, loss on bits 1..7 of a byte
    ('lose', 0.9960, 0, (0x123, [0xCA, 0xFE]), (0x122, [0x11, 0x22, 0x33])),   # winner 0.4 % fast
    ('lose', 1.0120, 0, (0x123, [0xCA, 0xFE]), (0x122, [0x11, 0x22, 0x33])),   # winner 1.2 % slow
    ('lose', 0.9960, 0, (0x2A5, [0x42]), (0x2A4, [0x11, 0x22, 0x33])),          # loss on bit 8 of a byte, fast
    ('lose', 1.0120, 0, (0x2A5, [0x42]), (0x2A4, [0x11, 0x22, 0x33])),          # same, slow
]
# Measured windows (logs/can_tx_mismatch_sweep_1129.log): golden ACK read passes at 0.9955 .. 1.0 and with the ACK
# released up to 282 clk late; a +1-tick ACK sample fails at <= 0.9962, a -1-tick one at >= 264 clk late. Golden
# receives the winner up to 1.2 % slow (fails at 1.3 %); a -1-tick sample after the loss fails at 1.2 %.


async def can_tx_mismatch_case(h, node, kind, ratio, late, chip, other):
    node.bit, node.sp, node.rise_late = CAN_BIT * ratio, int(0.75 * CAN_BIT * ratio), late
    nerr = len(node.errors)
    if kind == 'lose':
        node.send(*other)
    pad, bits, rb, st = await can_tx(h, *chip)
    f = node.frames[-1] if node.frames else {}
    ok, why = True, ''
    if kind == 'ack':
        if st & ST_FLAG:
            ok, why = False, 'FLAG set'
        elif (f.get('ident'), f.get('data'), f.get('crc_ok'), f.get('acked')) != (chip[0], chip[1], True, True):
            ok, why = False, f'node saw {f.get("ident")} crc_ok {f.get("crc_ok")} acked {f.get("acked")}'
        elif rb[:len(bits)] != bits:
            ok, why = False, 'readback differs from the sent stream'
        elif rb[len(bits):] != [0] + [1] * 15:
            ok, why = False, f'ACK byte read back as {rb[len(bits):]}'
    else:
        frames = can_split(rb)
        rx = can_parse(frames[0]) if len(frames) == 1 else None
        if not st & ST_FLAG:
            ok, why = False, 'no FLAG (arbitration loss not seen)'
        elif node.tx_done[-1:] != [None]:
            ok, why = False, f'node lost? {node.tx_done[-1:]}'
        elif not rx or (rx.get('ident'), rx.get('data'), rx.get('crc_ok')) != (other[0], other[1], True):
            ok, why = False, f'chip received {len(frames)} frame(s): {rx}'
    if len(node.errors) > nerr:
        ok, why = False, why + f' node errors {node.errors[nerr:][:3]}'
    return ok, why


@cocotb.test(timeout_time=80, timeout_unit="ms")
async def test_can_tx_clock_mismatch(dut):
    """can_tx.pe against a node whose clock is off or whose recessive edges are slow. The chip must still get its
    frame ACKed and read the ACK slot / ACK delimiter right, and after losing arbitration to a fast or slow winner
    it must receive the winner's frame with a good CRC-15. The off-nominal cases sit just inside the golden
    firmware's window, so a TX-side sample point one tick early or late fails one of them (see
    docs/fw_mutants_can_tx_rerun_1129.md)."""
    import json
    cases = json.loads(os.environ['CAN_TXMM_JSON']) if os.environ.get('CAN_TXMM_JSON') else CAN_TXMM_CASES
    h, node = await can_setup(dut, 'can_tx.pe', env='CAN_TX_FW')
    bad = []
    for kind, ratio, late, chip, other in cases:
        chip = (chip[0], list(chip[1]))
        other = (other[0], list(other[1])) if other else None
        ok, why = await can_tx_mismatch_case(h, node, kind, ratio, late, chip, other)
        dut._log.info(f'CAN TX mismatch {kind}: node bit x{ratio:.4f}, rising edges +{late} clk, chip {chip[0]:#05x}'
                      f'{" vs node %#05x" % other[0] if other else ""}: {"PASS" if ok else "FAIL " + why}')
        if not ok:
            bad.append((kind, ratio, late, chip[0], why))
        node.bit, node.sp, node.rise_late = CAN_BIT, CAN_SP, 0
        await ClockCycles(dut.clk, 4 * CAN_BIT)
    if not os.environ.get('CAN_TXMM_SWEEP'):
        assert not bad, bad


# End of frame (2026-11-30, updated 2026-12-01). can_tx.pe ends the readback at the 8th recessive bit in a row after
# a dominant bit (Y = 7 at the receive loop's dominant branch: ACK delimiter + EOF bits 1..7), or at the 7th counting
# from a recessive ACK slot (Y = 6 at the ackslot label; unacknowledged, the host retransmits anyway). These
# scenarios make that count observable; the earlier tests could not tell 6 from 7 (docs/fw_mutants_can_tx_rerun_1130.md).
def can_eof_readback(post):
    """Host-side model of the firmware's end-of-frame rule: the bus bits from the ACK slot on, up to and including
    the 8th recessive bit in a row after a dominant bit (7th if the ACK slot itself is recessive), padded with 1s to
    a byte."""
    out, run, need = [], 0, 7
    for b in post:
        out.append(b)
        run, need = (run + 1, need) if b else (0, 8)
        if run == need:
            break
    return out + [1] * (-len(out) % 8)


def can_lost_readback_len(rb, lost):
    """After a lost arbitration the engine reads the winner's frame until 8 recessive bits in a row (a frame
    has at most 5, thanks to bit stuffing), pads that byte with 1s, pushes it and halts. Returns the readback
    length that implies, in bits (2026-12-04: pins the exact byte count, not just the decoded frame)."""
    run = 0
    for i in range(lost + 1, len(rb)):
        run = run + 1 if rb[i] else 0
        if run == 8:
            return (i // 8 + 1) * 8, i
    return None, None


@cocotb.test(timeout_time=80, timeout_unit="ms")
async def test_can_tx_end_of_frame(dut):
    """1) A receiver flags an error at EOF bit 6 (local form error at EOF bit 5): the readback must show it, so the
    host knows to retransmit. 2) The same flag at EOF bit 7 must also show (ISO 11898-1: the frame is valid for its
    transmitter only after EOF bit 7; until 2026-12-01 the engine halted at EOF bit 6 and missed it). 3) The chip
    (0x100, no data) loses at ID bit 3 of the first stream byte to 0x0F8, whose ID then has 5 recessive bits in a
    row: the receive loop must not take that run for an end of frame (it is reset by every dominant bit and needs 8)."""
    h, node = await can_setup(dut, 'can_tx.pe', env='CAN_TX_FW')
    for e, ident, data in [(6, 0x123, [0xDE, 0xAD]), (7, 0x555, [0xA5])]:
        node.eof_flag = (e, 6)
        pad, bits, rb, st = await can_tx(h, ident, data)
        await ClockCycles(dut.clk, 8 * CAN_BIT)          # the node finishes the error delimiter
        f = node.frames[-1]
        assert not st & ST_FLAG and (f['ident'], f['data'], f['crc_ok'], f['acked']) == (ident, data, True, True), f
        assert rb[:len(bits)] == bits, 'readback differs from the sent stream'
        post = [0, 1] + [1 if not (e <= i < e + 6) else 0 for i in range(1, 8 + 12)] + [1] * 8
        want = can_eof_readback(post)
        assert rb[len(bits):] == want, (e, rb[len(bits):], want)
        assert 0 in rb[len(bits) + 1:], (e, 'error flag not seen')
        dut._log.info(f'CAN TX error flag at EOF bit {e}: readback after the stream {rb[len(bits):]} '
                      f'(flag seen, host retransmits)')
    # 3) late recessive run after losing arbitration
    node.send(0x0F8, [0x3C])
    pad, bits, rb, st = await can_tx(h, 0x100, [])
    lost = next(i for i, (a, b) in enumerate(zip(bits, rb)) if a != b)
    assert lost == pad + 3 and lost % 8 != 7 and st & ST_FLAG, (lost, pad, hex(st))   # ID bit 3, bits 1..7 path
    assert rb[lost + 1:lost + 7] == [1] * 5 + [0], rb[lost + 1:lost + 7]                # 5 recessive, stuff bit
    frames = can_split(rb)
    rx = can_parse(frames[0]) if len(frames) == 1 else None
    assert rx and (rx['ident'], rx['data'], rx['crc_ok']) == (0x0F8, [0x3C], True), (len(frames), rx)
    assert node.tx_done[-1] is None and node.frames[-1]['ident'] == 0x0F8
    assert node.chip_edges == {0}, sorted(node.chip_edges)
    assert not node.errors, node.errors[:5]
    dut._log.info(f'CAN TX lost at ID bit 3 (stream bit {lost}) to 0x0F8, 5 recessive bits follow: winner received '
                  f'intact')
    want, _ = can_lost_readback_len(rb, lost)
    assert len(rb) == want, (len(rb), want)
    # 4) lost arbitration whose 8th recessive bit after the frame is the LAST bit of a readback byte (found by
    #    tools/can_tx_eof_equiv.py, 2026-12-03): the engine must halt on that byte, with no extra byte after it.
    #    Chip 0x7F0 [01 02] loses to 0x730 [0F F0] (nobody ACKs: the chip only listens once it has lost).
    node.send(0x730, [0x0F, 0xF0])
    pad, bits, rb, st = await can_tx(h, 0x7F0, [0x01, 0x02])
    lost = next(i for i, (a, b) in enumerate(zip(bits, rb)) if a != b)
    assert st & ST_FLAG and bits[lost] == 1 and rb[lost] == 0, (lost, hex(st))
    frames = can_split(rb)
    rx = can_parse(frames[0]) if len(frames) == 1 else None
    assert rx and (rx['ident'], rx['data'], rx['crc_ok']) == (0x730, [0x0F, 0xF0], True), (len(frames), rx)
    want, e = can_lost_readback_len(rb, lost)
    assert e is not None and e % 8 == 7, ('test setup: the 8th recessive bit should end a byte', e)
    assert len(rb) == want, f'readback {len(rb) // 8} bytes, want {want // 8} (an extra byte after the frame end)'
    assert node.tx_done[-1] is None and node.frames[-1]['ident'] == 0x730
    assert node.chip_edges == {0}, sorted(node.chip_edges)
    assert not node.errors, node.errors[:5]
    dut._log.info(f'CAN TX lost to 0x730, frame end on a byte boundary (bit {e}): {len(rb) // 8} bytes, none extra')


# ---------------------------------------------------------------- 10BASE-T link pulses
# IEEE 802.3 clause 14 (link test pulse, NLP): one pulse about 100 ns wide every 16 +- 8 ms.
# Clause 28 (auto-negotiation FLP burst): 17 clock pulses 125 +- 14 us apart; a data pulse
# 62.5 +- 7 us after a clock pulse means 1, no pulse means 0; D0 first; bursts 16 +- 8 ms apart.
# The model times every TD+ pulse from the waveform; TD- must never leave 0.
ETH_W_MIN, ETH_W_MAX = 80, 150          # pulse width window used by this model, ns


class EthPulses:
    def __init__(self, dut):
        self.dut, self.pulses, self.errors = dut, [], []

    async def run(self):
        from cocotb.triggers import Edge
        from cocotb.utils import get_sim_time
        prev, t_rise = 0, None
        while True:
            await Edge(self.dut.uio_out)
            v = int(self.dut.uio_out.value)
            if (v >> 1) & 1 and (int(self.dut.uio_oe.value) >> 1) & 1:
                self.errors.append('TD- driven high')
            b = v & 1
            t = get_sim_time('ns')
            if b and not prev:
                t_rise = t
                oe = int(self.dut.uio_oe.value)
                if (oe & 3) != 3:
                    self.errors.append(f'pulse with TD+/TD- not both driven (oe={oe & 3:#x})')
            elif prev and not b:
                w = t - t_rise
                if not ETH_W_MIN <= w <= ETH_W_MAX:
                    self.errors.append(f'pulse width {w} ns')
                self.pulses.append(t_rise)
            prev = b


def eth_decode_burst(ts):
    """Split pulse times (ns) into clock and data pulses; return (word, gaps) or raise."""
    clocks, word, i = [ts[0]], 0, 1
    while len(clocks) < 17:
        nxt = ts[i]
        d = nxt - clocks[-1]
        if 55_500 <= d <= 69_500:                 # data pulse: a 1
            word |= 1 << (len(clocks) - 1)
            i += 1
            nxt = ts[i]
            d = nxt - clocks[-1]
        assert 111_000 <= d <= 139_000, f'clock pulse spacing {d} ns'
        clocks.append(nxt)
        i += 1
    return word, clocks, i


async def eth_setup(dut):
    cocotb.start_soon(Clock(dut.clk, CLK_PS, unit='ps').start())
    h = await setup(dut, None, 0, clock=False)
    from test import fw
    await h.load(halt_fill(fw(os.environ.get('ETH_FW', 'eth_link.pe'))))
    await h.clkdiv(4)                # 48 MHz / 5: 104.2 ns tick
    m = EthPulses(dut)
    cocotb.start_soon(m.run())
    await h.ctrl(run=1)
    return h, m


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def test_eth_link_pulses(dut):
    """FIFO empty: normal link pulses, ~100 ns wide, 16 +- 8 ms apart; TD- stays low."""
    h, m = await eth_setup(dut)
    await ClockCycles(dut.clk, int(50_000_000 / CLK_NS))    # 50 ms
    assert not m.errors, m.errors[:5]
    assert len(m.pulses) >= 3, m.pulses
    gaps = [b - a for a, b in zip(m.pulses, m.pulses[1:])]
    assert all(8_000_000 <= g <= 24_000_000 for g in gaps), gaps
    dut._log.info(f'NLP intervals {[round(g / 1e6, 3) for g in gaps]} ms')


@cocotb.test(timeout_time=80, timeout_unit="ms")
async def test_eth_flp_bursts(dut):
    """Two link code words sent as FLP bursts decode to the same 16 bits; then NLPs resume."""
    h, m = await eth_setup(dut)
    words = [0x0021, 0xA5C3]          # 0x0021: selector 802.3, 10BASE-T half duplex
    starts = []
    for wd in words:
        await ClockCycles(dut.clk, 2000)
        n0 = len(m.pulses)
        await h.push([wd & 0xFF, wd >> 8])
        await ClockCycles(dut.clk, int(20_000_000 / CLK_NS))   # burst is ~2 ms, then a 16 ms gap
        burst = m.pulses[n0:]
        got, clocks, used = eth_decode_burst(burst)
        assert got == wd, f'decoded {got:#06x}, sent {wd:#06x}'
        starts.append(clocks[0])
        dut._log.info(f'FLP word {wd:#06x} ok, burst {round((clocks[-1] - clocks[0]) / 1e3, 1)} us')
    await ClockCycles(dut.clk, int(20_000_000 / CLK_NS))
    assert not m.errors, m.errors[:5]
    tail = [t for t in m.pulses if t > starts[-1] + 3_000_000]
    assert len(tail) >= 1, 'link pulses resume after the last burst'

