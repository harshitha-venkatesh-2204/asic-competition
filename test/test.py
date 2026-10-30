# SPDX-License-Identifier: Apache-2.0
"""cocotb tests for the protocol-emulator ASIC.

Every protocol check uses an independent Python model of the far-end device
(UART decoder/driver, SPI slave, I2C slave); the expected values come from the
test stimulus, never from the RTL.
"""
import os, random, sys
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, RisingEdge, FallingEdge, ReadOnly, Timer

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools'))
from peasm import assemble  # noqa: E402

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

    async def load(self, words):
        for a, w in enumerate(words):
            await self.xfer([0x80 | a, w >> 8, w & 0xFF])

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


async def setup(dut, prog, div):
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
    for bad in ('jmp nowhere', 'set x 200', 'out 9', 'frob', 'nop [16]', 'nop\n' * 33):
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
