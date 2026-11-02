# SPDX-License-Identifier: Apache-2.0
"""USB 1.1 device tests. The host side (packet encoding, CRCs, NRZI, stuffing, decoding of the
device's answers) is the independent Python model tools/usbref.py; expected descriptor bytes are
written out here from the USB spec layout, not read from the RTL."""
import os, random, sys
import cocotb
from cocotb.triggers import ClockCycles, FallingEdge, ReadOnly, RisingEdge
sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools'))
from test import setup                      # noqa: E402
import usbref as U                           # noqa: E402

DEV_DESC = [18, 1, 0x10, 0x01, 0, 0, 0, 8, 0x09, 0x12, 0x01, 0x00, 0x00, 0x01, 0, 0, 0, 1]
CFG_DESC = [9, 2, 18, 0, 1, 1, 0, 0x80, 50, 9, 4, 0, 0, 0, 0xFF, 0, 0, 0]


class UsbHost:
    def __init__(self, dut, h, ls=False, skew=False, drift=0.0, seed=1):
        self.dut, self.h, self.ls = dut, h, ls
        self.P = 32 if ls else 4
        self.lvl = 'J'
        # Real-line impairments (off by default): `skew` makes D+ and D- change one clock apart in a
        # random order on every J<->K transition, so the device sees a 1-clock SE0 or SE1 glitch;
        # `drift` is the host's bit-rate error (e.g. +0.0025 = +0.25 %), applied by accumulating
        # fractional bit times so edges wander across the device's sampling phase.
        self.skew, self.drift, self.rnd = skew, drift, random.Random(seed)
        self.cur, self.pend, self.glitches = (1, 1), None, 0
        # inter-packet delay bookkeeping, sampled on falling edges by _drive: clock count of the host's
        # last SE0-to-J pin transition and of the device's last output-enable rise (start of its SYNC)
        self.clk_n, self.t_j, self.t_oe, self.oe_prev, self.ipd = 0, None, None, 0, []
        h.ui |= (1 << 3) | ((1 << 4) if ls else 0)
        dut.ui_in.value = h.ui
        self.task = cocotb.start_soon(self._drive())

    def _pins(self, s):
        if s == '0':
            return 0, 0
        j = (s == 'J')
        return (0, 1) if (j == self.ls) else (1, 0)          # (dp, dm)

    async def _drive(self):
        while True:
            await FallingEdge(self.dut.clk)
            self.clk_n += 1
            oe = int(self.dut.uio_oe.value) & 1
            if oe and not self.oe_prev:
                self.t_oe = self.clk_n
            self.oe_prev = oe
            if oe:
                dp, dm = 1, 1                                  # release while the device talks
                self.pend = None
            elif self.pend is not None:                        # second half of a skewed edge
                dp, dm = self.pend; self.pend = None
            else:
                dp, dm = self._pins(self.lvl)
                if self.skew and dp != self.cur[0] and dm != self.cur[1]:
                    self.pend = (dp, dm); self.glitches += 1
                    dp, dm = (dp, self.cur[1]) if self.rnd.random() < 0.5 else (self.cur[0], dm)
            if self.cur == (0, 0) and (dp, dm) == self._pins('J'):
                self.t_j = self.clk_n
            self.cur = (dp, dm)
            v = (self.dut._ext_shadow & ~3) | dp | (dm << 1)
            self.dut._ext_shadow = v
            self.dut.ext_val.value = v

    def line(self):
        b = int(self.dut.bus.value)
        dp, dm = b & 1, (b >> 1) & 1
        if dp == dm:
            return '0' if dp == 0 else '1'
        return 'J' if (dp == 1) != self.ls else 'K'

    async def bus_reset(self, clocks=400):
        self.lvl = '0'
        await ClockCycles(self.dut.clk, clocks)
        self.lvl = 'J'
        await ClockCycles(self.dut.clk, 20 * self.P)

    async def send(self, pkt, corrupt_bit=None, drop_sync=0, eop_se0=2.0):
        syms = U.encode(pkt)[drop_sync:]          # hubs may eat leading SYNC bits
        if corrupt_bit is not None:
            i = 8 + corrupt_bit
            syms[i] = 'K' if syms[i] == 'J' else 'J'
        # eop_se0: SE0 part of the EOP in bit times (sources: FS 1.92..2.1, LS 1.875..2.25,
        # USB 2.0 tables 7-9/7-10; receivers must accept down to ~1 bit time)
        width = [1.0] * (len(syms) - 3) + [eop_se0 / 2, eop_se0 / 2, 1.0]
        t = 0.0; done = 0
        for s, wd in zip(syms, width):
            self.lvl = s
            t += wd * self.P * (1.0 + self.drift)
            n = int(round(t)) - done; done += n
            await ClockCycles(self.dut.clk, n)
        await ClockCycles(self.dut.clk, self.P)

    async def recv(self, timeout_bits=24):
        dut = self.dut
        t_j = self.t_j
        for w in range(timeout_bits * self.P):
            await RisingEdge(dut.clk)
            await ReadOnly()
            if (int(dut.uio_oe.value) & 1) and self.line() == 'K':
                break
        else:
            return None
        if t_j is not None and self.t_oe is not None and self.t_oe > t_j:
            # USB 2.0 7.1.18.1: a responding device leaves >= 2 and <= 6.5 bit times between the
            # SE0-to-J transition of the host's EOP and the J-to-K edge that starts its reply
            # (measured at the pins with half-clock resolution; a reply that began while the host was
            # still finishing its own bit is caught here as a too-short gap)
            ipd = (self.t_oe - t_j) / self.P
            self.ipd.append(ipd)
            if not self.drift:
                assert 2.0 <= ipd <= 6.5, ('inter-packet delay out of spec (bit times)', ipd)
        await ClockCycles(dut.clk, self.P // 2)
        syms = []
        for _ in range(200):
            await ReadOnly()
            s = self.line()
            syms.append(s)
            if s == '0':
                break
            await ClockCycles(dut.clk, self.P)
        eop = []                                       # EOP must be SE0, SE0, J
        for _ in range(2):
            await ClockCycles(dut.clk, self.P)
            await ReadOnly()
            eop.append(self.line())
        assert eop == ['0', 'J'], ('bad EOP after first SE0', eop)
        assert int(dut.uio_oe.value) & 1, 'EOP J bit must be driven by the device, not left to the pull-up'
        await ClockCycles(dut.clk, 4 * self.P)
        pkt, err = U.decode(syms)
        assert not err, 'device sent a bit-stuffing violation'
        return pkt

    async def xact(self, pkt):
        await self.send(pkt)
        return await self.recv()

    async def handshake(self, name):
        await self.send([U.pid_byte(name)])

    def check_data(self, pkt, pid):
        assert pkt is not None, 'no answer'
        assert pkt[0] == U.pid_byte(pid), (hex(pkt[0]), pid)
        assert U.residual_ok(pkt[1:], 16), ('bad CRC16 from device', pkt)
        return pkt[1:-2]

    async def setup_req(self, addr, req):
        await self.send(U.token('SETUP', addr))
        r = await self.xact(U.data('DATA0', req))
        assert r == [U.pid_byte('ACK')], r

    async def control_read(self, addr, req, maxp=8):
        await self.setup_req(addr, req)
        out, tog = [], 1
        while True:
            await self.send(U.token('IN', addr))
            d = self.check_data(await self.recv(), 'DATA1' if tog else 'DATA0')
            await self.handshake('ACK')
            out += d; tog ^= 1
            if len(d) < maxp:
                break
        await self.send(U.token('OUT', addr))
        assert await self.xact(U.data('DATA1', [])) == [U.pid_byte('ACK')]
        return out

    async def control_nodata(self, addr, req):
        await self.setup_req(addr, req)
        await self.send(U.token('IN', addr))
        assert self.check_data(await self.recv(), 'DATA1') == []
        await self.handshake('ACK')


def get_desc(t, n):
    return [0x80, 6, 0, t, 0, 0, n & 0xFF, n >> 8]


async def enumerate_(dut, ls, clock=True, **imp):
    h = await setup(dut, None, 0, clock=clock)
    u = UsbHost(dut, h, ls, **imp)
    await ClockCycles(dut.clk, 10)
    assert int(dut.uio_oe.value) & 0b100 and int(dut.uio_out.value) & 0b100, 'pull-up not driven'
    await u.bus_reset()
    assert await u.control_read(0, get_desc(1, 64)) == DEV_DESC
    await u.control_nodata(0, [0, 5, 0x2A, 0, 0, 0, 0, 0])            # SET_ADDRESS 42
    await u.send(U.token('IN', 0))
    assert await u.recv() is None, 'device still answers on address 0'
    assert await u.control_read(42, get_desc(2, 9)) == CFG_DESC[:9]
    assert await u.control_read(42, get_desc(2, 255)) == CFG_DESC
    await u.control_nodata(42, [0, 9, 1, 0, 0, 0, 0, 0])              # SET_CONFIGURATION 1
    st = await h.xfer([0x06, 0]); req = await h.xfer([0x07, 0]); pk = await h.xfer([0x08, 0])
    assert st[1] == 0x80 | 42, hex(st[1])
    assert req[1] == 9
    dut._log.info(f'enumerated ({"LS" if ls else "FS"}), device counted {pk[1]} good packets; '
                  f'reply inter-packet delay {min(u.ipd):.2f}..{max(u.ipd):.2f} bit times')
    return u, h


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def test_usb_fs_enumeration(dut):
    """Full-speed: reset, GET_DESCRIPTOR(device) over 3 packets with toggles, SET_ADDRESS,
    GET_DESCRIPTOR(config) short and long, SET_CONFIGURATION; host SPI sees the result."""
    await enumerate_(dut, False)


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def test_usb_ls_enumeration(dut):
    """Same sequence at low speed (inverted J/K, 32 clocks per bit)."""
    await enumerate_(dut, True)


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def test_usb_error_handling(dut):
    """Lost ACK -> identical retransmission; bad CRC5/CRC16 and bit errors -> silence;
    wrong address/endpoint -> silence; idle IN -> NAK; unsupported request -> STALL;
    bus reset clears the address."""
    h = await setup(dut, None, 0)
    u = UsbHost(dut, h)
    await u.bus_reset()
    await u.send(U.token('IN', 0))
    assert await u.recv() == [U.pid_byte('NAK')]
    # truncated SYNC (as forwarded by hubs): still understood
    for d in (1, 2, 3, 4):
        await u.send(U.token('IN', 0), drop_sync=d)
        assert await u.recv() == [U.pid_byte('NAK')], ('lost packet with short SYNC', d)
    await u.setup_req(0, get_desc(1, 18))
    await u.send(U.token('IN', 0)); a = await u.recv()          # host "loses" this packet
    await u.send(U.token('IN', 0)); b = await u.recv()
    assert a == b and a[0] == U.pid_byte('DATA1'), (a, b)
    await u.handshake('ACK')
    await u.send(U.token('IN', 0)); c = await u.recv()
    assert c[0] == U.pid_byte('DATA0') and c[1:-2] == DEV_DESC[8:16]
    await u.handshake('ACK')
    # corrupted token: an IN whose CRC5 field is hit (address/endpoint intact) must get no NAK
    for bit in range(19, 24):
        await u.send(U.token('IN', 0), corrupt_bit=bit)
        assert await u.recv() is None, ('accepted IN with bad CRC5', bit)
    # corrupted SETUP data (CRC16): no reply at all
    await u.send(U.token('SETUP', 0))
    for bit in (9, 30, 70):
        await u.send(U.data('DATA0', get_desc(1, 18)), corrupt_bit=bit)
        assert await u.recv() is None, bit
    # wrong address and wrong endpoint: ignored
    await u.send(U.token('IN', 5)); assert await u.recv() is None
    await u.send(U.token('IN', 0, 1)); assert await u.recv() is None
    # unsupported request (GET_DESCRIPTOR string) -> STALL in the data stage
    await u.setup_req(0, get_desc(3, 255))
    await u.send(U.token('IN', 0))
    assert await u.recv() == [U.pid_byte('STALL')]
    # bus reset drops the address
    await u.control_nodata(0, [0, 5, 7, 0, 0, 0, 0, 0])
    assert (await h.xfer([0x06, 0]))[1] == 7
    await u.bus_reset()
    assert (await h.xfer([0x06, 0]))[1] == 0


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def test_usb_random_out_packets(dut):
    """200 random OUT data packets (incl. all-ones payloads that force maximal bit stuffing):
    good CRC -> ACK, any single flipped bit -> silence."""
    rnd = random.Random(7)
    h = await setup(dut, None, 0)
    u = UsbHost(dut, h)
    await u.bus_reset()
    acks = drops = 0
    for i in range(200):
        n = rnd.randrange(0, 9)
        pay = [0xFF] * n if i % 10 == 0 else [rnd.randrange(256) for _ in range(n)]
        await u.send(U.token('OUT', 0))
        pkt = U.data(rnd.choice(['DATA0', 'DATA1']), pay)
        if i % 3 == 2:
            await u.send(pkt, corrupt_bit=rnd.randrange(8, 8 * (len(pkt) - 1)))
            assert await u.recv() is None, (i, pay); drops += 1
        else:
            assert await u.xact(pkt) == [U.pid_byte('ACK')], (i, pay); acks += 1
    dut._log.info(f'random OUT packets: {acks} ACKed, {drops} corrupted & ignored')


def stall():
    return [U.pid_byte('STALL')]


@cocotb.test(timeout_time=40, timeout_unit="ms")
async def test_usb_chapter9_requests(dut):
    """USB 2.0 chapter-9 corner cases added after the human-style review (docs/AI_USB.md):
    GET_STATUS / GET_CONFIGURATION, request-type checking, out-of-range SET_ADDRESS /
    SET_CONFIGURATION -> STALL, SET_CONFIGURATION 0, short wLength, OUT/SETUP protocol errors."""
    h = await setup(dut, None, 0)
    u = UsbHost(dut, h)
    await u.bus_reset()
    assert await u.control_read(0, [0x80, 0, 0, 0, 0, 0, 2, 0]) == [0, 0]      # GET_STATUS
    assert await u.control_read(0, [0x80, 8, 0, 0, 0, 0, 1, 0]) == [0]         # GET_CONFIGURATION
    assert await u.control_read(0, get_desc(1, 12)) == DEV_DESC[:12]           # 8 + 4 bytes
    assert await u.control_read(0, [0x80, 0, 0, 0, 0, 0, 1, 0]) == [0]         # GET_STATUS, wLength 1
    for bad in ([0x00, 6, 0, 1, 0, 0, 18, 0],     # GET_DESCRIPTOR with host->device type
                [0, 5, 200, 0, 0, 0, 0, 0],       # SET_ADDRESS 200 (> 127)
                [0, 9, 2, 0, 0, 0, 0, 0],         # SET_CONFIGURATION 2 (only 1 exists)
                [0x80, 0xF0, 0, 0, 0, 0, 0, 0]):  # vendor/unknown bRequest 0xF0
        await u.setup_req(0, bad)
        await u.send(U.token('IN', 0))
        assert await u.recv() == stall(), bad
    assert (await h.xfer([0x07, 0]))[1] == 0xF0, 'last bRequest visible to the host'
    await u.send(U.token('OUT', 0))                                            # OUT while stalled
    assert await u.xact(U.data('DATA1', [])) == stall()
    await u.send(U.token('SETUP', 0))                                          # SETUP data as DATA1
    assert await u.xact(U.data('DATA1', get_desc(1, 18))) == stall()
    await u.send(U.token('SETUP', 0))                                          # SETUP with 2 bytes
    assert await u.xact(U.data('DATA0', [0x80, 6])) == stall()
    await u.control_nodata(0, [0, 5, 0x50, 0, 0, 0, 0, 0])                     # SET_ADDRESS 0x50
    await u.control_nodata(0x50, [0, 9, 1, 0, 0, 0, 0, 0])
    assert await u.control_read(0x50, [0x80, 8, 0, 0, 0, 0, 1, 0]) == [1]
    assert (await h.xfer([0x06, 0]))[1] == 0x80 | 0x50
    await u.control_nodata(0x50, [0, 9, 0, 0, 0, 0, 0, 0])                     # SET_CONFIGURATION 0
    assert (await h.xfer([0x06, 0]))[1] == 0x50, 'configured must clear'
    await u.send(U.token('OUT', 0x50))                                         # OUT while idle: ACK
    assert await u.xact(U.data('DATA0', [1, 2])) == [U.pid_byte('ACK')]


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def test_usb_bus_robustness(dut):
    """Line-level robustness: SYNC+EOP with no PID, SOF tokens and unsolicited ACKs are ignored
    without disturbing the next transaction; LS keep-alives (2-bit SE0) are not bus resets; the
    device can be switched LS -> FS and still enumerates."""
    h = await setup(dut, None, 0)
    u = UsbHost(dut, h, ls=True)
    await u.bus_reset()
    await u.control_nodata(0, [0, 5, 0x15, 0, 0, 0, 0, 0])
    p0 = (await h.xfer([0x08, 0]))[1]
    await u.send([])                                   # SYNC then EOP: no PID byte at all
    assert await u.recv() is None
    await u.handshake('ACK')                           # ACK nobody asked for
    assert await u.recv() is None
    for f in (0, 0x7FF, 0x2AA):                        # SOF frame numbers
        await u.send(U.token('SOF', f & 0x7F, f >> 7))
        assert await u.recv() is None
    for _ in range(3):                                 # LS keep-alive: SE0 for 2 bit times
        u.lvl = '0'; await ClockCycles(dut.clk, 2 * u.P); u.lvl = 'J'
        await ClockCycles(dut.clk, 10 * u.P)
    assert (await h.xfer([0x06, 0]))[1] == 0x15, 'keep-alive must not reset the address'
    # PID 0x0F (MDATA, unknown to a FS device): counted as a good packet, otherwise ignored.
    # (Added while hunting mutant M09; M09 is equivalent at the device boundary, see docs/usb_mutants.md.)
    await u.send([0x0F])
    assert await u.recv() is None
    await ClockCycles(dut.clk, 10 * u.P)
    p1 = (await h.xfer([0x08, 0]))[1]
    assert p1 - p0 == 5, ('zero-byte packet must not count; ACK + 3 SOF + MDATA do', p0, p1)
    await u.send(U.token('IN', 0x15))
    assert await u.recv() == [U.pid_byte('NAK')]
    # switch to full speed: polarity and bit time change, pull-up moves to D+
    u.ls, u.P = False, 4
    h.ui &= ~(1 << 4); dut.ui_in.value = h.ui
    await ClockCycles(dut.clk, 20)
    await u.bus_reset()
    assert (await h.xfer([0x06, 0]))[1] == 0
    assert await u.control_read(0, get_desc(1, 18)) == DEV_DESC
    # babble: a 20-byte DATA0 with no token before it (byte counter saturates) is ignored
    await u.send(U.data('DATA0', list(range(20))))
    assert await u.recv() is None
    assert await u.control_read(0, get_desc(1, 18)) == DEV_DESC


@cocotb.test(timeout_time=200, timeout_unit="ms")
async def test_usb_line_impairments(dut):
    """Full enumeration with D+/D- skew (1-clock SE0/SE1 glitch on every J<->K edge, random order)
    combined with host bit-rate error at the USB 1.1 tolerance limits (FS +-0.25 %, LS +-1.5 %) and at
    +-2 % for margin. Before the usb_rx resync fix, FS at -0.25 % with skew lost the first SETUP.
    D+ and D- go through separate 2-flop synchronisers, so this is the case a CDC reviewer asks about."""
    for i, (ls, d) in enumerate(((False, +0.0025), (False, -0.0025), (True, +0.015), (True, -0.015),
                                   (False, +0.02), (False, -0.02), (True, +0.02), (True, -0.02))):
        u, h = await enumerate_(dut, ls, clock=(i == 0), skew=True, drift=d, seed=int(1e4 * d) & 0xFFFF)
        u.task.cancel()
        assert u.glitches > 500, u.glitches
        dut._log.info(f'{"LS" if ls else "FS"} drift {d:+.2%}: enumerated through {u.glitches} skewed edges')


def stuff_violation(pkt):
    """Line symbols for `pkt` with its first stuffed 0 sent as a 1 (no transition): the data bits and
    CRC stay intact and byte-aligned, so only the receiver's bit-stuffing check can reject it."""
    bits = U.lsb_bits([0x80] + list(pkt))
    out, ones, level, hit = [], 0, 'J', False
    def emit(b):
        nonlocal level
        if b == 0:
            level = 'K' if level == 'J' else 'J'
        out.append(level)
    for b in bits:
        emit(b)
        ones = ones + 1 if b else 0
        if ones == 6:
            emit(1 if not hit else 0); hit = True; ones = 0
    assert hit
    return out + ['0', '0', 'J']


@cocotb.test(timeout_time=80, timeout_unit="ms")
async def test_usb_mutation_gaps(dut):
    """Checks added for survivors of the automated USB mutation campaign (tools/mutate_usb_auto.py,
    docs/usb_mutants_auto.md). Each line names the mutant(s) it kills. Expected values come from the
    USB 2.0 spec (ch. 9 / 7.1), not from the RTL. The UsbHost now also checks, on every reply, the
    reply inter-packet delay (2..6.5 bit times, 7.1.18.1; A431) and that the EOP's J bit is driven (A130)."""
    for ls in (False, True):
        h = await setup(dut, None, 0, clock=not ls)
        u = UsbHost(dut, h, ls)
        await u.bus_reset()
        # A030: a DATA0 whose stuffed bit is missing (7 ones on the line) but whose bits and CRC are
        # otherwise intact must be dropped (7.1.9: a stuffing violation is an error) -> no ACK
        await u.send(U.token('OUT', 0))
        syms = stuff_violation(U.data('DATA0', [0xFF, 0x00]))
        for sym in syms:
            u.lvl = sym; await ClockCycles(dut.clk, u.P)
        await ClockCycles(dut.clk, u.P)
        assert await u.recv() is None, 'accepted a packet with a bit-stuffing violation'
        await ClockCycles(dut.clk, 1)
        # A176: the receiver must not decode the device's own transmissions: one IN -> NAK
        # exchange is exactly one good received packet
        p0 = (await h.xfer([0x08, 0]))[1]
        await u.send(U.token('IN', 0))
        assert await u.recv() == [U.pid_byte('NAK')]
        await ClockCycles(dut.clk, 10 * u.P)
        p1 = (await h.xfer([0x08, 0]))[1]
        assert (p1 - p0) & 0xFF == 1, ('own NAK counted as a received packet?', p0, p1)
        # A267: a duplicate ACK must not advance the descriptor pointer a second time
        await u.setup_req(0, get_desc(1, 18))
        await u.send(U.token('IN', 0)); d = u.check_data(await u.recv(), 'DATA1')
        assert d == DEV_DESC[:8]
        await u.handshake('ACK'); await ClockCycles(dut.clk, 4 * u.P)
        await u.handshake('ACK'); await ClockCycles(dut.clk, 4 * u.P)       # duplicate
        await u.send(U.token('IN', 0)); d = u.check_data(await u.recv(), 'DATA0')
        assert d == DEV_DESC[8:16], ('duplicate ACK skipped a chunk', d)
        # A269: data lost on the way to the host (no ACK), an SOF, then the retried IN gets the
        # same chunk with the same toggle (8.6.4); the SOF is not an ACK
        await u.send(U.token('SOF', 0x15, 0)); assert await u.recv() is None
        await u.send(U.token('IN', 0)); d2 = u.check_data(await u.recv(), 'DATA0')
        assert d2 == DEV_DESC[8:16], ('SOF taken as ACK', d2)
        await u.handshake('ACK')
        await u.send(U.token('IN', 0)); d3 = u.check_data(await u.recv(), 'DATA1')
        assert d3 == DEV_DESC[16:18]
        await u.handshake('ACK')
        await u.send(U.token('OUT', 0)); assert await u.xact(U.data('DATA1', [])) == [U.pid_byte('ACK')]
        # A406: wLength between the descriptor size and size+32 -> exactly the descriptor (9.4.3)
        for wl in (19, 20, 50):
            assert await u.control_read(0, get_desc(1, wl)) == DEV_DESC, wl
        # A382: wLength >= 256 (high byte set) -> whole descriptor, not a zero-length reply
        assert await u.control_read(0, get_desc(2, 0x100)) == CFG_DESC
        assert await u.control_read(0, get_desc(1, 0x1FF)) == DEV_DESC
        # A408/A409/A411: GET_STATUS with wLength > 2 returns exactly 2 bytes (9.4.5)
        assert await u.control_read(0, [0x80, 0, 0, 0, 0, 0, 8, 0]) == [0, 0]
        # A412/A413/A415: GET_CONFIGURATION with wLength > 1 returns exactly 1 byte (9.4.2)
        assert await u.control_read(0, [0x80, 8, 0, 0, 0, 0, 8, 0]) == [0]
        # A482: GET_STATUS while configured is still (0, 0): bus powered, no remote wakeup
        await u.control_nodata(0, [0, 9, 1, 0, 0, 0, 0, 0])
        assert await u.control_read(0, [0x80, 0, 0, 0, 0, 0, 2, 0]) == [0, 0]
        assert await u.control_read(0, [0x80, 8, 0, 0, 0, 0, 8, 0]) == [1]
        # EOP width corners (A431-style timing, found while writing these checks): the reply gap is
        # measured from the host's SE0-to-J, so it must hold for the shortest and longest legal host
        # EOP, and a receiver-minimum 1-bit SE0 must still end the packet
        for se0 in ((1.92, 2.1, 1.0) if not ls else (1.875, 2.25, 1.0)):
            await u.send(U.token('IN', 0), eop_se0=se0)
            assert await u.recv() == [U.pid_byte('NAK')], ('EOP SE0 width', se0)
        dut._log.info(f'{"LS" if ls else "FS"}: reply inter-packet delay '
                      f'{min(u.ipd):.2f}..{max(u.ipd):.2f} bit times over {len(u.ipd)} replies')
        u.task.cancel()


async def send_syms(u, syms):
    for s in syms:
        u.lvl = s
        await ClockCycles(u.dut.clk, u.P)
    await ClockCycles(u.dut.clk, u.P)


@cocotb.test(timeout_time=200, timeout_unit="ms")
async def test_usb_resync_margins(dut):
    """Receiver timing recovery without D+/D- skew, and the SYNC acceptance rule (2026-11-01, written
    for survivors of the automated mutation campaign, docs/usb_mutants_auto.md).
    - Clean edges (no SE0/SE1 transient) must re-time the bit sampler: full enumeration with the host
      bit rate off by +-2 % (above the USB 1.1 limits FS +-0.25 %, LS +-1.5 %) and no skew. Until now
      clock error was only exercised together with skew, so the clean-edge resync path was untested.
    - SYNC: up to 4 of the 8 SYNC bits may be lost in hubs (USB 2.0 7.1.10 / 11.x), so a token whose
      SYNC kept only KJKK must be answered; the design accepts a SYNC only after >= 3 zero bits (the
      rule documented in usb_phy.v), so a 2-zero preamble (idle J, K, J, J) must not start a packet."""
    for i, (ls, d) in enumerate(((False, +0.02), (False, -0.02), (True, +0.02), (True, -0.02))):
        u, h = await enumerate_(dut, ls, clock=(i == 0), drift=d)
        u.task.cancel()
        dut._log.info(f'{"LS" if ls else "FS"} drift {d:+.2%}, no skew: enumerated')
    for ls in (False, True):
        h = await setup(dut, None, 0, clock=False)
        u = UsbHost(dut, h, ls)
        await u.bus_reset()
        for drop in (0, 2, 3, 4):
            await u.send(U.token('IN', 0), drop_sync=drop)
            assert await u.recv() == [U.pid_byte('NAK')], ('truncated SYNC not accepted', drop)
        syms = U.encode(U.token('IN', 0))
        assert syms[:8] == list('KJKJKJKK'), syms[:8]
        inv = {'J': 'K', 'K': 'J'}
        short = ['K', 'J', 'J'] + [inv.get(s, s) for s in syms[8:-3]] + syms[-3:]
        await send_syms(u, short)
        assert await u.recv() is None, 'a 2-zero preamble was taken as a SYNC'
        await u.send(U.token('IN', 0))
        assert await u.recv() == [U.pid_byte('NAK')]
        u.task.cancel()
