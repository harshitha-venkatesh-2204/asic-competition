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
from test import setup, bus, set_ext, ST_TX_FULL, ST_RX_EMPTY

CLK_PS = 20834                      # 48 MHz, the project clock (info.yaml clock_hz)
CLK_NS = CLK_PS / 1000.0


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
    await h.load(fw(os.environ.get('WS2812_FW', 'ws2812.pe')))   # override: mutation runs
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
    await h.load(fw(os.environ.get('ONEWIRE_FW', 'onewire.pe')))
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


async def ps2_setup(dut):
    cocotb.start_soon(Clock(dut.clk, CLK_PS, unit='ps').start())
    h = await setup(dut, None, 0, clock=False)
    from test import fw
    await h.load(fw(os.environ.get('PS2_FW', 'ps2_device.pe')))
    await h.clkdiv(479)              # 48 MHz / 480 = 10 us tick
    await h.ctrl(run=1)
    return h


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def test_ps2_device_scancodes(dut):
    """Keyboard scancodes (make 'A', break 'A', extended right-arrow) plus 0x00/0xFF and random bytes."""
    h = await ps2_setup(dut)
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
    h = await ps2_setup(dut)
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
