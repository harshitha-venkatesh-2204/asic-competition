# SPDX-License-Identifier: Apache-2.0
"""cocotb tests for the protocol-emulator ASIC.

Every protocol check uses an independent Python model of the far-end device
(UART decoder/driver, SPI slave, I2C slave); the expected values come from the
test stimulus, never from the RTL.
"""
import json, os, random, sys
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, RisingEdge, FallingEdge, ReadOnly, Timer

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools'))
from peasm import assemble  # noqa: E402

GL = os.environ.get('GATES') == 'yes'   # gate-level run: no internal hierarchy available
TRACE = os.path.join(os.path.dirname(__file__), 'rtl_pin_trace.json')
FW = os.path.join(os.path.dirname(__file__), '..', 'firmware')
HALF = 4  # host SPI half period in clocks (HSCK = clk/8)


class Host:
    """Bit-banged host SPI master on ui_in[0]=SCK, [1]=CS_N, [2]=MOSI; MISO=uo_out[0]."""

    def __init__(self, dut):
        self.dut = dut
        self.ui = 0b010

    def _set(self, sck=None, cs=None, mosi=None):
        for b, v in ((0, sck), (1, cs), (2, mosi)):
            if v is not None:
                self.ui = (self.ui & ~(1 << b)) | (v << b)
        self.dut.ui_in.value = self.ui

    async def xfer(self, data):
        dut = self.dut
        out = []
        self._set(cs=0, sck=0)
        await ClockCycles(dut.clk, HALF)
        for byte in data:
            r = 0
            for i in range(7, -1, -1):
                self._set(mosi=(byte >> i) & 1)
                await ClockCycles(dut.clk, HALF)
                self._set(sck=1)
                await ReadOnly()
                r = (r << 1) | (int(dut.uo_out.value) & 1)
                await ClockCycles(dut.clk, HALF)
                self._set(sck=0)
            out.append(r)
        await ClockCycles(dut.clk, HALF)
        self._set(cs=1)
        await ClockCycles(dut.clk, HALF * 2)
        return out

    async def load(self, words, verify=True):
        for a, w in enumerate(words):
            await self.xfer([0x80 | a, w >> 8, w & 0xFF])
        if verify:                                   # read every word back (0x40|a)
            for a, w in enumerate(words):
                r = await self.xfer([0x40 | a, 0, 0])
                assert (r[1] << 8 | r[2]) == w, f'imem[{a}] readback {r} != {w:#06x}'

    async def clkdiv(self, d):
        await self.xfer([0x01, d >> 8, d & 0xFF])

    async def ctrl(self, run=0, rst=0, clr=0):
        await self.xfer([0x02, run | (rst << 1) | (clr << 2)])

    async def push(self, data):
        await self.xfer([0x03] + list(data))

    async def pop(self):
        return (await self.xfer([0x04, 0]))[1]

    async def status(self):
        return (await self.xfer([0x05, 0]))[1]


def set_ext(dut, line, v):
    """Drive one external line (1 = release). Keeps a shadow copy because cocotb
    signal writes are applied later in the timestep (read-back would be stale)."""
    cur = getattr(dut, '_ext_shadow', 0xFF)
    cur = (cur & ~(1 << line)) | ((1 if v else 0) << line)
    dut._ext_shadow = cur
    dut.ext_val.value = cur


def fw(name):
    with open(os.path.join(FW, name)) as f:
        return assemble(f.read())


async def setup(dut, prog, div, clock=True):
    if clock:
        cocotb.start_soon(Clock(dut.clk, 20, unit='ns').start())
    dut.ena.value = 1
    dut.ui_in.value = 0b010
    dut.ext_val.value = 0xFF
    dut._ext_shadow = 0xFF
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 5)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 5)
    h = Host(dut)
    if prog is not None:
        await h.load(fw(prog) if isinstance(prog, str) else prog)
        await h.clkdiv(div)
        await h.ctrl(run=1)
    return h


def bus(dut):
    return int(dut.bus.value)


ST_RX_EMPTY, ST_TX_EMPTY, ST_TX_FULL, ST_FLAG, ST_HALT = 0x02, 0x08, 0x10, 0x80, 0x40


# ---------------------------------------------------------------- host / ISA
@cocotb.test(timeout_time=5, timeout_unit="ms")
async def test_reset_and_status(dut):
    h = await setup(dut, None, 0)
    assert int(dut.uio_oe.value) == 0, 'no pin driven after reset'
    st = await h.status()
    assert st == ST_RX_EMPTY | ST_TX_EMPTY, hex(st)
    await h.push([1, 2, 3, 4])                       # 4-deep TX FIFO
    st = await h.status()
    assert st & ST_TX_FULL and not st & ST_TX_EMPTY, hex(st)
    await h.push([5])                                # dropped, no corruption
    await h.ctrl(rst=1)
    st = await h.status()
    assert st == ST_RX_EMPTY | ST_TX_EMPTY, 'soft reset clears FIFOs'


@cocotb.test(timeout_time=5, timeout_unit="ms")
async def test_isa_loop_counts(dut):
    """pull N; movy; toggle a pin Y+1 times via jmp y--; flag; halt."""
    prog = assemble("""
        set oe 0 1
        pull
        movy
    l:  set pin 0 1
        set pin 0 0
        jmp y-- l
        flag 1
        halt
    """)
    h = await setup(dut, prog, 0)
    cnt = [0]

    async def count():
        prev = 0
        while True:
            await RisingEdge(dut.clk)
            v = int(dut.uio_out.value) & 1
            cnt[0] += (v and not prev)
            prev = v
    cocotb.start_soon(count())
    await h.push([9])
    await ClockCycles(dut.clk, 400)
    pulses = cnt[0]
    assert pulses == 10, pulses
    st = await h.status()
    assert st & ST_FLAG and st & ST_HALT, hex(st)


@cocotb.test(timeout_time=5, timeout_unit="ms")
async def test_assembler_rejects_bad_input(dut):
    from peasm import AsmError
    for bad in ('jmp nowhere', 'set x 200', 'out 9', 'frob', 'nop [16]', 'nop\n' * 65):
        try:
            assemble(bad)
        except AsmError:
            continue
        raise AssertionError(f'accepted: {bad!r}')


# ---------------------------------------------------------------- UART
async def uart_decode(dut, pin, bit_clks, n):
    got = []
    while len(got) < n:
        while (bus(dut) >> pin) & 1:
            await RisingEdge(dut.clk)
        await ClockCycles(dut.clk, bit_clks // 2)
        assert (bus(dut) >> pin) & 1 == 0, 'start bit'
        b = 0
        for i in range(8):
            await ClockCycles(dut.clk, bit_clks)
            b |= ((bus(dut) >> pin) & 1) << i
        await ClockCycles(dut.clk, bit_clks)
        assert (bus(dut) >> pin) & 1 == 1, 'stop bit'
        got.append(b)
    return got


async def uart_drive(dut, pin, bit_clks, b, stop=1):
    def put(v):
        set_ext(dut, pin, v)
    for v in [0] + [(b >> i) & 1 for i in range(8)] + [stop]:
        put(v)
        await ClockCycles(dut.clk, bit_clks)
    put(1)
    await ClockCycles(dut.clk, bit_clks)


@cocotb.test(timeout_time=5, timeout_unit="ms")
async def test_uart_tx(dut):
    div = 1
    bit = 8 * (div + 1)
    h = await setup(dut, 'uart_tx.pe', div)
    data = [0x55, 0xA5, 0x00, 0xFF] + [random.randrange(256) for _ in range(12)]
    mon = cocotb.start_soon(uart_decode(dut, 0, bit, len(data)))
    for b in data:                               # keep FIFO fed -> back-to-back frames
        while (await h.status()) & ST_TX_FULL:
            pass
        await h.push([b])
    got = await mon
    assert got == data, (got, data)


@cocotb.test(timeout_time=5, timeout_unit="ms")
async def test_uart_tx_slow_baud(dut):
    div = 12
    h = await setup(dut, 'uart_tx.pe', div)
    mon = cocotb.start_soon(uart_decode(dut, 0, 8 * (div + 1), 2))
    await h.push([0x3C, 0xC3])
    assert await mon == [0x3C, 0xC3]


@cocotb.test(timeout_time=5, timeout_unit="ms")
async def test_uart_rx(dut):
    div = 3
    bit = 8 * (div + 1)
    h = await setup(dut, 'uart_rx.pe', div)
    data = [0x00, 0xFF, 0x5A] + [random.randrange(256) for _ in range(5)]
    for i in range(0, len(data), 4):
        for b in data[i:i + 4]:
            await uart_drive(dut, 1, bit, b)         # back-to-back frames
        got = [await h.pop() for _ in data[i:i + 4]]
        assert got == data[i:i + 4], (got, data)
    assert not (await h.status()) & ST_FLAG
    # framing error: stop bit 0 -> flag set; receiver recovers afterwards
    await uart_drive(dut, 1, bit, 0x81, stop=0)
    await ClockCycles(dut.clk, 4 * bit)
    st = await h.status()
    assert st & ST_FLAG, hex(st)
    await h.pop()
    await h.ctrl(run=1, clr=1)
    await uart_drive(dut, 1, bit, 0x42)
    assert await h.pop() == 0x42
    assert not (await h.status()) & ST_FLAG


@cocotb.test(timeout_time=5, timeout_unit="ms")
async def test_uart_rx_baud_tolerance(dut):
    """Sender 3% fast and 3% slow still decodes."""
    div = 3
    bit = 8 * (div + 1)
    h = await setup(dut, 'uart_rx.pe', div)
    for b, clks in ((0xA7, round(bit * 0.97)), (0x1E, round(bit * 1.03))):
        await uart_drive(dut, 1, clks, b)
        assert await h.pop() == b
    assert not (await h.status()) & ST_FLAG


# ---------------------------------------------------------------- SPI
SCK, MOSI, MISO, CS = 2, 3, 4, 5


async def spi_slave(dut, replies, log):
    """Mode-0 slave: MISO valid before first rising edge, shifted on falling edges."""
    def put(v):
        set_ext(dut, MISO, v)
    for rep in replies:
        while (bus(dut) >> CS) & 1:
            await RisingEdge(dut.clk)
        rx, sh = 0, rep
        put((sh >> 7) & 1)
        for i in range(8):
            while not (bus(dut) >> SCK) & 1:
                await RisingEdge(dut.clk)
            rx = (rx << 1) | ((bus(dut) >> MOSI) & 1)
            while (bus(dut) >> SCK) & 1:
                await RisingEdge(dut.clk)
            sh = (sh << 1) & 0xFF
            put((sh >> 7) & 1)
        while not (bus(dut) >> CS) & 1:
            await RisingEdge(dut.clk)
        log.append(rx)


@cocotb.test(timeout_time=5, timeout_unit="ms")
async def test_spi_master(dut):
    h = await setup(dut, 'spi_master.pe', 1)
    tx = [0x9F, 0x00, 0xA5, 0x3C, 0xFF, 0x01]
    rep = [0x5A, 0xC3, 0x81, 0x7E, 0x00, 0xF0]
    log = []
    s = cocotb.start_soon(spi_slave(dut, rep, log))
    await h.push(tx[:4])
    got = []
    for _ in range(4):
        while (await h.status()) & ST_RX_EMPTY:
            pass
        got.append(await h.pop())
    await h.push(tx[4:])
    for _ in range(2):
        while (await h.status()) & ST_RX_EMPTY:
            pass
        got.append(await h.pop())
    await s
    assert log == tx, ('slave saw', log)
    assert got == rep, ('master read', got)
    assert (bus(dut) >> CS) & 1, 'CS released'


# ---------------------------------------------------------------- I2C
SCL, SDA = 6, 7


class I2CSlave:
    """Open-drain I2C slave model with optional clock stretching."""

    def __init__(self, dut, addr, stretch=0):
        self.dut, self.addr, self.stretch = dut, addr, stretch
        self.frames, self.cur, self.events = [], None, []

    def pull(self, line, low):
        set_ext(self.dut, line, not low)

    async def run(self):
        dut = self.dut
        prev = bus(dut)
        bits, nbits, ack_next, addressed = 0, 0, False, False
        while True:
            await RisingEdge(dut.clk)
            await ReadOnly()
            v = bus(dut)
            scl, sda = (v >> SCL) & 1, (v >> SDA) & 1
            pscl, psda = (prev >> SCL) & 1, (prev >> SDA) & 1
            prev = v
            await Timer(1, 'ns')
            if scl and pscl and psda and not sda:          # START
                self.events.append('S'); self.cur = []; bits = nbits = 0; addressed = False
                continue
            if scl and pscl and not psda and sda:          # STOP
                self.events.append('P')
                if self.cur is not None:
                    self.frames.append(self.cur)
                self.cur = None
                continue
            if self.cur is None:
                continue
            if scl and not pscl:                           # rising SCL: sample
                if nbits < 8:
                    bits = (bits << 1) | sda; nbits += 1
                continue
            if not scl and pscl:                           # falling SCL
                if ack_next:                               # end of ACK clock
                    self.pull(SDA, False); ack_next = False; nbits = 0; bits = 0
                    continue
                if nbits == 8:
                    if not self.cur and (bits >> 1) == self.addr:
                        addressed = True
                    self.cur.append(bits)
                    if addressed:
                        self.pull(SDA, True)               # ACK
                    ack_next = True
                    if self.stretch:
                        self.pull(SCL, True)
                        await ClockCycles(dut.clk, self.stretch)
                        self.pull(SCL, False)
                        prev = bus(dut)


async def i2c_write(h, data):
    await h.push([len(data) - 1] + list(data))
    out = []
    for _ in data:
        while (await h.status()) & ST_RX_EMPTY:
            pass
        out.append(await h.pop())
    return out


@cocotb.test(timeout_time=5, timeout_unit="ms")
async def test_i2c_write_ack_nack(dut):
    h = await setup(dut, 'i2c_master_write.pe', 1)
    sl = I2CSlave(dut, 0x50)
    cocotb.start_soon(sl.run())
    st = await i2c_write(h, [0x50 << 1, 0x12, 0xA5])
    assert st == [0x00, 0x00, 0x00], st
    st = await i2c_write(h, [0x51 << 1, 0x34])       # wrong address -> NACK
    assert st[0] == 0x80, st
    await ClockCycles(dut.clk, 50)
    assert sl.frames == [[0xA0, 0x12, 0xA5], [0xA2, 0x34]], sl.frames
    assert sl.events == ['S', 'P', 'S', 'P'], sl.events
    v = bus(dut)
    assert (v >> SCL) & 1 and (v >> SDA) & 1, 'bus released when idle'
    assert int(dut.uio_out.value) >> 6 == 0, 'open drain: never drive high'


@cocotb.test(timeout_time=5, timeout_unit="ms")
async def test_i2c_clock_stretch(dut):
    h = await setup(dut, 'i2c_master_write.pe', 1)
    sl = I2CSlave(dut, 0x3C, stretch=40)
    cocotb.start_soon(sl.run())
    st = await i2c_write(h, [0x3C << 1, 0x00, 0xFF, 0x55])
    assert st == [0, 0, 0, 0], st
    await ClockCycles(dut.clk, 50)
    assert sl.frames == [[0x78, 0x00, 0xFF, 0x55]], sl.frames


# ---------------------------------------------------------------- reset
@cocotb.test(timeout_time=5, timeout_unit="ms")
async def test_soft_reset_mid_frame(dut):
    h = await setup(dut, 'uart_tx.pe', 7)
    await h.push([0x00, 0x11])
    await ClockCycles(dut.clk, 100)
    assert int(dut.uio_oe.value) & 1
    await h.ctrl(rst=1)
    assert int(dut.uio_oe.value) == 0 and int(dut.uio_out.value) == 0
    st = await h.status()
    assert st == ST_RX_EMPTY | ST_TX_EMPTY, hex(st)
    await h.ctrl(run=1)
    mon = cocotb.start_soon(uart_decode(dut, 0, 64, 1))
    await ClockCycles(dut.clk, 20)
    await h.push([0x7E])
    assert await mon == [0x7E]


# ================================================================ v2 tests
async def drain_feed(h, data, nresp):
    """Feed bytes into the TX FIFO one at a time (never overflow it) while draining
    responses from the RX FIFO, so neither FIFO can deadlock the engine."""
    data, got = list(data), []
    while data or len(got) < nresp:
        st = await h.status()
        if not st & ST_RX_EMPTY:
            got.append(await h.pop())
        elif data and not st & ST_TX_FULL:
            await h.push([data.pop(0)])
    return got


@cocotb.test(timeout_time=5, timeout_unit="ms")
async def test_imem_64_words_readback(dut):
    """Fill all 64 words; a jump chain visits the top of memory and HALTs at word 63."""
    prog = assemble('\n'.join(['nop'] * 62 + ['jmp end', 'end: halt']))
    assert len(prog) == 64
    h = await setup(dut, prog, 0)          # load() reads back and compares all 64 words
    await ClockCycles(dut.clk, 200)
    st = await h.status()
    assert st & ST_HALT, hex(st)
    assert (int(dut.uo_out.value) >> 5) == 63 & 7, 'pc[2:0] on uo[7:5]'
    if not GL:
        assert int(dut.user_project.core.pc.value) == 63


async def spi_slave_mode(dut, mode, replies, log):
    cpol, cpha = mode >> 1, mode & 1
    act = 1 - cpol

    def sck():
        return (bus(dut) >> SCK) & 1

    async def until(cond):
        while not cond():
            await RisingEdge(dut.clk)
    for rep in replies:
        await until(lambda: not (bus(dut) >> CS) & 1)
        assert sck() == cpol, f'mode {mode}: SCK idle level at CS assert'
        rx, sh = 0, rep
        if cpha == 0:
            set_ext(dut, MISO, (sh >> 7) & 1)
        for i in range(8):
            await until(lambda: sck() == act)              # leading edge
            if cpha == 0:
                rx = (rx << 1) | ((bus(dut) >> MOSI) & 1)
            else:
                set_ext(dut, MISO, (sh >> (7 - i)) & 1)
            await until(lambda: sck() != act)              # trailing edge
            if cpha == 0:
                set_ext(dut, MISO, (sh >> (6 - i)) & 1 if i < 7 else 1)
            else:
                rx = (rx << 1) | ((bus(dut) >> MOSI) & 1)
        await until(lambda: (bus(dut) >> CS) & 1)
        log.append(rx)


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def test_spi_modes_0_to_3(dut):
    rnd = random.Random(11)
    for mode in range(4):
        h = await setup(dut, f'spi_mode{mode}.pe', 1 + mode, clock=(mode == 0))   # also vary the clock divider
        tx = [rnd.randrange(256) for _ in range(5)]
        rep = [rnd.randrange(256) for _ in range(5)]
        log = []
        s = cocotb.start_soon(spi_slave_mode(dut, mode, rep, log))
        got = await drain_feed(h, tx, len(tx))
        await s
        assert log == tx, (mode, 'slave saw', log, tx)
        assert got == rep, (mode, 'master read', got, rep)
        dut.rst_n.value = 0                                  # next mode from a clean chip
        await ClockCycles(dut.clk, 3)


@cocotb.test(timeout_time=5, timeout_unit="ms")
async def test_uart_tx_8e1_parity(dut):
    h = await setup(dut, 'uart_tx_8e1.pe', 3)            # 8 ticks/bit * 4 clk = 32 clk/bit
    data = [0x00, 0xFF, 0x01, 0x80, 0x55, 0xA5, 0x7F, 0x3C]
    bitc = 32

    async def dec(n):
        out = []
        for _ in range(n):
            while (bus(dut) >> 0) & 1:
                await RisingEdge(dut.clk)
            await ClockCycles(dut.clk, bitc // 2)
            assert (bus(dut) & 1) == 0
            bits = []
            for i in range(10):
                await ClockCycles(dut.clk, bitc)
                bits.append(bus(dut) & 1)
            b = sum(v << i for i, v in enumerate(bits[:8]))
            out.append((b, bits[8], bits[9]))
        return out
    mon = cocotb.start_soon(dec(len(data)))
    for b in data:
        while (await h.status()) & ST_TX_FULL:
            pass
        await h.push([b])
    got = await mon
    for (b, p, stop), want in zip(got, data):
        assert b == want, (hex(b), hex(want))
        assert p == bin(want).count('1') % 2, f'parity of {want:#x}'
        assert stop == 1


@cocotb.test(timeout_time=10, timeout_unit="ms")
async def test_uart_echo_standalone(dut):
    h = await setup(dut, 'uart_echo.pe', 1)              # 16 clk per bit
    bitc = 16
    data = [0x41, 0x00, 0xFF, 0x96]
    mon = cocotb.start_soon(uart_decode(dut, 0, bitc, len(data)))
    for b in data:
        await uart_drive(dut, 1, bitc, b)
        await ClockCycles(dut.clk, bitc * 11)            # half duplex: let the echo finish
    assert await mon == data
    host = [await h.pop() for _ in data]
    assert host == data
    # framing error: byte not echoed, flag raised, engine recovers
    await uart_drive(dut, 1, bitc, 0x12, stop=0)
    await ClockCycles(dut.clk, bitc * 4)
    assert (await h.status()) & ST_FLAG
    assert await h.pop() == 0x12                      # host still sees the raw byte
    assert (bus(dut) & 1) == 1, 'nothing echoed'
    mon = cocotb.start_soon(uart_decode(dut, 0, bitc, 1))
    await uart_drive(dut, 1, bitc, 0x5A)
    assert await mon == [0x5A]


class I2CMem:
    """I2C EEPROM-like slave: write [addr|0, ptr, data...]; read [addr|1] -> mem[ptr++].
    Supports repeated START and master ACK/NACK on reads."""

    def __init__(self, dut, addr):
        self.dut, self.addr = dut, addr
        self.mem = {}
        self.ptr = 0
        self.events = []
        self.master_acks = []

    def sda(self, low):
        set_ext(self.dut, SDA, not low)

    async def run(self):
        dut = self.dut
        prev = bus(dut)
        st, bits, n, rd, first = 'idle', 0, 0, False, True
        out = 0
        while True:
            await RisingEdge(dut.clk)
            await ReadOnly()
            v = bus(dut)
            scl, sda = (v >> SCL) & 1, (v >> SDA) & 1
            pscl, psda = (prev >> SCL) & 1, (prev >> SDA) & 1
            prev = v
            await Timer(1, 'ns')
            if scl and pscl and psda and not sda:
                self.events.append('S'); st, bits, n = 'addr', 0, 0
                continue
            if scl and pscl and not psda and sda:
                self.events.append('P'); st = 'idle'
                continue
            if scl and not pscl:                                   # rising
                if st in ('addr', 'w'):
                    bits = (bits << 1) | sda; n += 1
                elif st == 'rack':
                    self.master_acks.append(sda == 0)
                continue
            if not (pscl and not scl):
                continue
            # falling edge
            if st in ('addr', 'w') and n == 8:
                if st == 'addr':
                    if (bits >> 1) != self.addr:
                        st = 'idle'; continue
                    rd, first = bits & 1, True
                elif first:
                    self.ptr, first = bits, False
                else:
                    self.mem[self.ptr] = bits; self.ptr = (self.ptr + 1) & 0xFF
                self.sda(True); st = 'ackclk'
            elif st == 'ackclk':
                self.sda(False)
                if rd:
                    out = self.mem.get(self.ptr, 0xEE); self.ptr = (self.ptr + 1) & 0xFF
                    n = 0; self.sda(not ((out >> 7) & 1)); st = 'r'
                else:
                    st, bits, n = 'w', 0, 0
            elif st == 'r':
                n += 1
                if n < 8:
                    self.sda(not ((out >> (7 - n)) & 1))
                else:
                    self.sda(False); st = 'rack'
            elif st == 'rack':
                if self.master_acks[-1]:
                    out = self.mem.get(self.ptr, 0xEE); self.ptr = (self.ptr + 1) & 0xFF
                    n = 0; self.sda(not ((out >> 7) & 1)); st = 'r'
                else:
                    st = 'idle'


async def idle(h):
    while not (await h.status()) & ST_TX_EMPTY:
        pass
    await ClockCycles(h.dut.clk, 100)


I2C_START, I2C_STOP, I2C_WR, I2C_RDA, I2C_RDN = 0, 1, 2, 3, 4


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def test_i2c_read_repeated_start(dut):
    h = await setup(dut, 'i2c_master.pe', 1)
    m = I2CMem(dut, 0x50)
    cocotb.start_soon(m.run())
    W = lambda b: [I2C_WR, b]
    # write 3 bytes at pointer 0x10
    prog = [I2C_START] + W(0xA0) + W(0x10) + W(0xDE) + W(0xAD) + W(0x5E) + [I2C_STOP]
    st = await drain_feed(h, prog, 5)
    await idle(h)
    assert st == [0] * 5, st
    assert m.mem == {0x10: 0xDE, 0x11: 0xAD, 0x12: 0x5E}, m.mem
    # set pointer, repeated START, read 3 bytes (ACK, ACK, NACK)
    prog = [I2C_START] + W(0xA0) + W(0x10) + [I2C_START] + W(0xA1) + [I2C_RDA, I2C_RDA, I2C_RDN, I2C_STOP]
    got = await drain_feed(h, prog, 6)
    await idle(h)
    assert got[:3] == [0, 0, 0], got
    assert got[3:] == [0xDE, 0xAD, 0x5E], [hex(x) for x in got]
    assert m.master_acks == [True, True, False], m.master_acks
    assert m.events == ['S', 'P', 'S', 'S', 'P'], m.events
    # address NACK through the interpreter
    got = await drain_feed(h, [I2C_START] + W(0x42 << 1) + [I2C_STOP], 1)
    await idle(h)
    assert got == [0x80], got
    await ClockCycles(dut.clk, 50)
    v = bus(dut)
    assert (v >> SCL) & 1 and (v >> SDA) & 1, 'bus released'
    assert int(dut.uio_out.value) >> 6 == 0, 'open drain'


# ---------------------------------------------------------------- ISA golden model
def isa_step(s, imem, tick, pins_in, aw=6):
    """Next-state function of pe_core for one clock, written from the ISA spec in
    docs/info.md (not from the RTL). FIFO ops are excluded from random programs."""
    s = dict(s)
    if not tick:
        return s
    s['ts'] = (s['ts'] + 1) & 0xFFFF
    if s['gl_pend']:                                        # GLITCH: restore 1 tick later
        m = 1 << s['gl_pin']
        s['out'] = (s['out'] & ~m) | (s['gl_out'] << s['gl_pin'])
        s['oe'] = (s['oe'] & ~m) | (s['gl_oe'] << s['gl_pin'])
        s['gl_pend'] = 0
    if s['dly']:
        s['dly'] -= 1
        return s
    ins = imem[s['pc']]
    op, dly, arg = ins >> 13, (ins >> 9) & 15, ins & 0x1FF
    pin = arg & 7
    pinv = (pins_in >> pin) & 1
    if op == 1 and pinv != (arg >> 8):
        return s                                            # WAIT stalls
    sub, lvl, code = (arg >> 7) & 3, (arg >> 6) & 1, (arg >> 3) & 7
    if op == 6 and sub == 2 and pinv != lvl and s['y']:
        s['y'] -= 1                                         # WITHIN: stall, spend budget
        return s
    if op == 6:
        v = None
        if sub in (1, 2):
            s['lb'] = pinv
            if code and pinv != lvl:
                v = code
        elif sub == 3 and not lvl:
            v = arg & 63
        elif sub == 3:
            s['fz_p'] = arg & 15
            s['fz_k'] = (arg >> 4) & 3
        if v is not None:
            if not s['viol_valid']:
                s.update(viol_valid=1, viol_code=v, viol_pc=s['pc'], viol_ts=(s['ts'] - 1) & 0xFFFF)
            s['viol_cnt'] = min(255, s['viol_cnt'] + 1)
    s['dly'] = dly
    npc = (s['pc'] + 1) % (1 << aw)
    if op == 0:
        c, x, y = (arg >> 6) & 7, s['x'], s['y']
        take = [True, x == 0, x != 0, y == 0, y != 0, s['lb'] == 1, None, None][c]
        if take:
            npc = arg & ((1 << aw) - 1)
        if c == 2 and x:
            s['x'] = x - 1
        if c == 4 and y:
            s['y'] = y - 1
    elif op == 1:
        s['lb'] = pinv
    elif op == 2:
        s['lb'] = pinv
        s['isr'] = ((s['isr'] << 1) | pinv) & 0xFF if arg & 8 else (pinv << 7) | (s['isr'] >> 1)
    elif op == 3:
        msb = arg & 8
        bit = (s['osr'] >> 7) & 1 if msb else s['osr'] & 1
        hit = fuzz_event(s)
        k = s['fz_k']
        nbit = bit
        if hit and k != 2:
            bit ^= 1
        s['osr'] = (s['osr'] << 1) & 0xFF if msb else s['osr'] >> 1
        m = 1 << pin
        if hit and k == 3:
            s.update(gl_pend=1, gl_pin=pin, gl_out=0 if arg & 16 else nbit,
                     gl_oe=(1 - nbit) if arg & 16 else 1)
        if hit and k == 2:                                  # DROP: release instead of drive
            s['out'] &= ~m
            s['oe'] &= ~m
        elif arg & 16:
            s['out'] &= ~m
            s['oe'] = (s['oe'] & ~m) | ((0 if bit else 1) << pin)
        else:
            s['out'] = (s['out'] & ~m) | (bit << pin)
            s['oe'] |= m
    elif op == 4:
        d, v, m = (arg >> 7) & 3, (arg >> 3) & 1, 1 << pin
        if d == 0:
            hit = fuzz_event(s) if s['fz_k'] & 1 else 0
            if hit and s['fz_k'] == 3:
                s.update(gl_pend=1, gl_pin=pin, gl_out=v, gl_oe=(s['oe'] >> pin) & 1)
            s['out'] = (s['out'] & ~m) | ((v ^ hit) << pin)
        elif d == 1:
            s['oe'] = (s['oe'] & ~m) | (v << pin)
        elif d == 2:
            s['x'] = arg & 0x7F
        else:
            s['y'] = arg & 0x7F
    elif op == 5:
        sub = (arg >> 6) & 7
        if sub == 2:
            s['flag'] = arg & 1
        elif sub == 4:
            s['x'] = s['osr']
        elif sub == 5:
            s['y'] = s['osr']
        elif sub == 6:
            s['isr'] = 0
        elif sub == 7:
            s['osr'] = s['isr']
    elif op == 7:
        s['halted'] = 1
        npc = s['pc']
    s['pc'] = npc
    return s


def fuzz_event(s):
    """One fuzzable pin write: returns 1 if corrupted; advances the LFSR while P != 0."""
    if not s['fz_p']:
        return 0
    hit = int((s['lfsr'] & 15) < s['fz_p'])
    s['fz_cnt'] = (s['fz_cnt'] + hit) & 0xFFFF
    s['lfsr'] = (s['lfsr'] >> 1) ^ (0xB400 if s['lfsr'] & 1 else 0)
    return hit


def rand_ins(rnd):
    op = rnd.choice([0, 0, 1, 2, 3, 3, 4, 4, 4, 5, 6, 7])
    dly = rnd.choice([0, 0, 0, rnd.randrange(16)])
    if op == 0:
        arg = (rnd.randrange(6) << 6) | rnd.randrange(64)       # no FIFO conditions
    elif op == 5:
        arg = (rnd.choice([2, 3, 4, 5, 6, 7]) << 6) | rnd.randrange(64)  # no PULL/PUSH
    elif op == 7:
        if rnd.random() < 0.7:
            op, arg = 6, rnd.randrange(512)                  # keep HALT rare
        else:
            arg = rnd.randrange(512)
    else:
        arg = rnd.randrange(512)
    return (op << 13) | (dly << 9) | arg


REGS = ('pc', 'dly', 'x', 'y', 'osr', 'isr', 'lb', 'flag', 'halted', 'ts', 'fz_p', 'fz_k', 'lfsr', 'fz_cnt',
        'gl_pend', 'gl_pin', 'gl_out', 'gl_oe',
        'viol_valid', 'viol_code', 'viol_pc', 'viol_ts', 'viol_cnt')


def snap(core):
    s = {k: int(getattr(core, k).value) for k in REGS}
    s['out'] = int(core.pins_out.value)
    s['oe'] = int(core.pins_oe.value)
    return s


@cocotb.test(timeout_time=200, timeout_unit="ms")
async def test_random_programs_vs_golden_model(dut):
    """Random 64-word programs; every clock the RTL next state must equal the
    golden ISA model's next state (lock-step, 10 programs x 1500 clocks).
    RTL run: also records every pin per clock to test/rtl_pin_trace.json.
    Gate-level run (GATES=yes): the netlist's pins must match that RTL trace clock for clock."""
    rnd = random.Random(int(os.environ.get('SEED', '2026')))
    core = None if GL else dut.user_project.core
    checked = 0
    trace = []
    ref = json.load(open(TRACE)) if GL else None
    for prog_i in range(10):
        prog = [rand_ins(rnd) for _ in range(64)]
        ext = rnd.randrange(256)
        h = await setup(dut, None, 0, clock=(prog_i == 0))
        set_ext(dut, 0, 1)
        dut.ext_val.value = ext
        dut._ext_shadow = ext
        await h.load(prog, verify=(prog_i == 0))
        await h.clkdiv(rnd.choice([0, 0, 1, 2]))
        await h.ctrl(run=1)
        await ReadOnly()
        for _ in range(1500):
            pins = [int(dut.uio_out.value), int(dut.uio_oe.value), int(dut.uo_out.value) & 0xFE]
            if GL:
                await RisingEdge(dut.clk)
                await ReadOnly()
                assert pins == ref[checked], (prog_i, checked, 'gl', pins, 'rtl', ref[checked])
                checked += 1
                continue
            trace.append(pins)
            s = snap(core)
            tick = int(core.tick.value)
            pins_in = int(core.pins_in.value)
            await RisingEdge(dut.clk)
            await ReadOnly()
            want = isa_step(s, prog, tick, pins_in)
            got = snap(core)
            assert got == want, (prog_i, s, 'tick', tick, 'want', want, 'got', got)
            checked += 1
        await Timer(1, 'ns')
        dut.rst_n.value = 0
        await ClockCycles(dut.clk, 2)
    if not GL:
        json.dump(trace, open(TRACE, 'w'))
    dut._log.info(f'lock-step clocks compared: {checked}')



@cocotb.test(timeout_time=200, timeout_unit="ms", skip=GL)
async def test_fuzz_kinds_vs_golden_model(dut):
    """Fuzzer-biased random programs (word 0 = fuzz P>=8 of each kind; OUT/SET heavy, incl.
    open-drain OUT): lock-step against the golden ISA model, 8 programs x 1500 clocks."""
    rnd = random.Random(int(os.environ.get('SEED', '2026')) + 7)
    core = dut.user_project.core
    faulted = 0
    for prog_i in range(8):
        k, p = prog_i % 4, rnd.randrange(8, 16)
        prog = [(6 << 13) | (3 << 7) | (1 << 6) | (k << 4) | p]
        while len(prog) < 64:
            op = rnd.choice([3, 3, 3, 4, 4, 0, 2, 5])       # IN + MOV osr<-isr give non-zero OUT data
            if op == 5:
                arg = 7 << 6
            elif op == 0:
                arg = rnd.randrange(64)                     # JMP always, anywhere
            elif op == 4:
                arg = rnd.choice([0, 0, 1]) << 7 | rnd.randrange(128)
            else:
                arg = rnd.randrange(512)
            prog.append((op << 13) | (rnd.choice([0, 0, 1, 3]) << 9) | arg)
        h = await setup(dut, None, 0, clock=(prog_i == 0))
        set_ext(dut, 0, 1)
        ext = rnd.randrange(256)
        dut.ext_val.value = ext
        dut._ext_shadow = ext
        await h.load(prog)
        await h.clkdiv(rnd.choice([0, 1]))
        await h.ctrl(run=1)
        await ReadOnly()
        for _ in range(1500):
            s = snap(core)
            tick = int(core.tick.value)
            pins_in = int(core.pins_in.value)
            await RisingEdge(dut.clk)
            await ReadOnly()
            want = isa_step(s, prog, tick, pins_in)
            got = snap(core)
            assert got == want, (prog_i, k, s, 'want', want, 'got', got)
        faulted += int(core.fz_cnt.value) > 0
        await Timer(1, 'ns')
        dut.rst_n.value = 0
        await ClockCycles(dut.clk, 2)
    assert faulted >= 6, faulted

# ---------------------------------------------------------------- coverage closure
@cocotb.test(timeout_time=20, timeout_unit="ms")
async def test_corners_full_width(dut):
    """Directed corner cases found as holes by Verilator line/toggle coverage: every pin
    driven both ways, X/Y bit 7, RX-full stall, oversize host commands, unused inputs,
    16-bit divider counting to 0xFFFF, and lowering the divider while running
    (regression for the bug the formal liveness property L1 found)."""
    src = ['pull']
    for v in (1, 0):
        src += [f'set pin {i} {v}' for i in range(8)] + [f'set oe {i} {v}' for i in range(8)]
    src += ['movx', 'movy', 'set x 0', 'set y 0', 'push', 'push', 'push', 'push', 'push', 'halt']
    h = await setup(dut, None, 0)
    h.ui |= 0xE0; h._set()                            # unused ui_in[7:5] (ui_in[3]=USB mode)
    await h.load(assemble('\n'.join(src)))
    await h.xfer([0x01, 0, 0, 0x55])                  # oversize clkdiv command: extra byte ignored
    await h.xfer([0x02, 1, 0x00])                     # run, extra byte ignored
    seen_out, seen_oe = 0, 0
    await h.push([0xFF])
    for _ in range(200):
        await ClockCycles(dut.clk, 1)
        seen_out |= int(dut.uio_out.value); seen_oe |= int(dut.uio_oe.value)
    assert seen_out == 0xFF and seen_oe == 0xFF, (hex(seen_out), hex(seen_oe))
    st = await h.status()
    assert not st & ST_HALT, 'fifth PUSH must stall on a full RX FIFO'
    assert await h.pop() == 0
    await ClockCycles(dut.clk, 20)
    assert (await h.status()) & ST_HALT
    # divider: count all 16 bits, then lower it on the fly
    await h.load(assemble('t: nop\njmp t'), verify=False)
    await h.ctrl(rst=1)
    await h.clkdiv(0xFFFF)
    await h.ctrl(run=1)
    await ClockCycles(dut.clk, 65600)
    await h.clkdiv(0)
    pcs = set()
    for _ in range(8):
        await ClockCycles(dut.clk, 1)
        pcs.add((int(dut.uo_out.value) >> 5) & 7)
    assert pcs == {0, 1}, f'core must tick immediately after clkdiv is lowered, saw pc {pcs}'
    await h.xfer([0x80, 0x12, 0x34, 0x99])            # oversize imem write
    dut.ena.value = 0
    await ClockCycles(dut.clk, 4)


# ================================================================ v3 robustness tests
async def wait_rx(h):
    while (await h.status()) & ST_RX_EMPTY:
        pass
    return await h.pop()


async def wait_line(dut, line, val, limit=100000):
    for _ in range(limit):
        await RisingEdge(dut.clk)
        await ReadOnly()
        if ((bus(dut) >> line) & 1) == val:
            return True
    return False


class RivalMaster:
    """Second I2C master on the same wires. It follows the chip's clock bit by bit (wired-AND on
    SDA); once the chip loses arbitration and lets go of SCL, it clocks the rest of its own byte,
    the (NACK) bit and a STOP by itself."""

    def __init__(self, dut, byte, half=12):
        self.dut, self.byte, self.half = dut, byte, half
        self.lost_at = None

    async def _clk_bit(self, bit):
        d = self.dut
        set_ext(d, SDA, bit)
        await ClockCycles(d.clk, self.half)
        set_ext(d, SCL, 1)
        await ClockCycles(d.clk, self.half)
        set_ext(d, SCL, 0)

    async def run(self):
        d = self.dut
        while True:                                         # START by the chip
            await RisingEdge(d.clk); await ReadOnly()
            v = bus(d)
            if (v >> SCL) & 1 and not (v >> SDA) & 1:
                break
        await Timer(1, 'ns')
        set_ext(d, SDA, 0)                                  # both masters issue START together
        i = 7
        while i >= 0:
            if not await wait_line(d, SCL, 0, 400):         # chip released SCL: it lost
                break
            await Timer(1, 'ns')
            set_ext(d, SDA, (self.byte >> i) & 1)
            await wait_line(d, SCL, 1)
            i -= 1
        self.lost_at = i                                    # bits left when the chip gave up
        await Timer(1, 'ns')
        set_ext(d, SCL, 0)
        for j in range(i, -1, -1):
            await self._clk_bit((self.byte >> j) & 1)
        await self._clk_bit(1)                              # ACK slot (nobody answers 0x48)
        set_ext(d, SDA, 0); await ClockCycles(d.clk, self.half)
        set_ext(d, SCL, 1); await ClockCycles(d.clk, self.half)
        set_ext(d, SDA, 1)                                  # STOP


@cocotb.test(timeout_time=10, timeout_unit="ms")
async def test_i2c_multimaster_arbitration(dut):
    """Two masters start together. Chip sends 0xA0 (addr 0x50), rival sends 0x90 (addr 0x48): the
    first difference is bit 5 (chip 1, rival 0) so the chip must lose there, release the bus at once,
    report 0x01 and drop the rest of its message. Its next message must then go through normally."""
    h = await setup(dut, 'i2c_master_arb.pe', 1)
    rv = RivalMaster(dut, 0x90)
    r = cocotb.start_soon(rv.run())
    await h.push([1, 0xA0, 0x12])
    assert await wait_rx(h) == 0x01, 'arbitration loss not reported'
    await r
    assert rv.lost_at == 4, ('chip must stop right after bit 5, the first differing bit', rv.lost_at)
    assert (int(dut.uio_oe.value) >> 6) == 0, 'loser must release SCL and SDA'
    await ClockCycles(dut.clk, 100)
    assert (await h.status()) & ST_RX_EMPTY, 'dropped bytes must not produce status'
    sl = I2CSlave(dut, 0x50)
    cocotb.start_soon(sl.run())
    assert await i2c_write(h, [0xA0, 0x34, 0x56]) == [0, 0, 0]
    await ClockCycles(dut.clk, 50)
    assert sl.frames[-1] == [0xA0, 0x34, 0x56], sl.frames


@cocotb.test(timeout_time=10, timeout_unit="ms")
async def test_i2c_clock_synchronisation(dut):
    """A slower master/slave holds SCL low for a random extra 0..40 clocks on every low phase
    (wired-AND clock synchronisation). Every bit must still arrive and be ACKed."""
    rnd = random.Random(3)
    h = await setup(dut, 'i2c_master_arb.pe', 1)
    sl = I2CSlave(dut, 0x50)
    cocotb.start_soon(sl.run())

    async def slow_clock():
        while True:
            await wait_line(dut, SCL, 0)
            await Timer(1, 'ns')
            set_ext(dut, SCL, 0)
            await ClockCycles(dut.clk, rnd.randrange(0, 41))
            set_ext(dut, SCL, 1)
            await wait_line(dut, SCL, 1)
    cocotb.start_soon(slow_clock())
    sent = []
    for _ in range(4):                    # 4-byte messages (TX FIFO depth)
        data = [0xA0] + [rnd.randrange(256) for _ in range(3)]
        assert await i2c_write(h, data) == [0] * 4
        sent.append(data)
    await ClockCycles(dut.clk, 100)
    assert sl.frames == sent, sl.frames


@cocotb.test(timeout_time=10, timeout_unit="ms")
async def test_watchdog_recovers_stuck_bus(dut):
    """A broken slave holds SCL low forever. Without the watchdog the engine waits forever; with
    command 0x09 w=1 it is soft-reset after (w+1)*256 clocks, releases the bus, sets status bit0,
    restarts and works again once the bus is free. 0x09 0 disables it; clearing works."""
    h = await setup(dut, 'i2c_master_write.pe', 1)
    await h.push([0, 0xA0])
    await ClockCycles(dut.clk, 60)
    set_ext(dut, SCL, 0)                         # stuck bus
    await ClockCycles(dut.clk, 3000)
    st = await h.status()
    assert not st & 1, 'watchdog must be off by default'
    await h.xfer([0x09, 1])
    await ClockCycles(dut.clk, 700)
    st = await h.status()
    assert st & 1, ('watchdog bit not set', hex(st))
    assert (int(dut.uio_oe.value) >> 6) == 0, 'bus must be released after watchdog reset'
    await h.ctrl(run=1, clr=1)
    assert not (await h.status()) & 1, 'WDT bit clears with control bit2'
    set_ext(dut, SCL, 1)                         # bus repaired
    sl = I2CSlave(dut, 0x50)
    cocotb.start_soon(sl.run())
    assert await i2c_write(h, [0xA0, 0x77]) == [0, 0]
    await h.xfer([0x09, 0])
    await h.xfer([0x09, 0xFF])                   # largest limit
    await ClockCycles(dut.clk, 70000)            # idle core waits on PULL (host): never a watchdog case
    assert not (await h.status()) & 1, 'watchdog must ignore an engine idling on PULL'
    await h.push([0, 0xA0]); await ClockCycles(dut.clk, 60)
    set_ext(dut, SCL, 0)                         # stuck again: (255+1)*256 = 65536 clocks
    await ClockCycles(dut.clk, 60000)
    assert not (await h.status()) & 1, 'fired early'
    await ClockCycles(dut.clk, 8000)
    assert (await h.status()) & 1, 'did not fire at the 0xFF limit'
    await h.xfer([0x09, 0, 0x5A])                # disable; a trailing byte is ignored
    await h.xfer([0x02, 0x04])                   # clear flags
    assert not (await h.status()) & 1


@cocotb.test(timeout_time=10, timeout_unit="ms")
async def test_watchdog_limit_lowered_mid_stall(dut):
    """Found by the watchdog formal proof (W2): if the host lowers the limit while the engine is
    already stalled past the new limit, an equality compare would miss and only fire after the
    16-bit counter wraps (~65k clocks). The limit is now an upper bound: it fires at once."""
    h = await setup(dut, 'i2c_master_write.pe', 1)
    await h.xfer([0x09, 8])                      # (8+1)*256 = 2304 clocks
    await h.push([0, 0xA0])
    await ClockCycles(dut.clk, 60)
    set_ext(dut, SCL, 0)                         # stuck bus
    await ClockCycles(dut.clk, 1500)
    assert not (await h.status()) & 1, 'fired early at limit 8'
    await h.xfer([0x09, 1])                      # lower the limit below the elapsed stall
    await ClockCycles(dut.clk, 800)
    st = await h.status()
    assert st & 1, ('watchdog missed after the limit was lowered', hex(st))
    assert (int(dut.uio_oe.value) >> 6) == 0, 'bus must be released after watchdog reset'
