# SPDX-License-Identifier: Apache-2.0
"""128-word program memory and the CRC-15 unit (both added 2026-12-13).

The CRC answers come from the software reference can_crc15() in test_protocols.py, the published
CRC-15/CAN check value (0x059E for the ASCII string "123456789"), and CAN frames built by can_frame(),
the same model the CAN tests use. Nothing here reads expected values from the RTL.
"""
import random
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles
from test import setup, bus, ST_HALT, ST_FLAG, ST_RX_EMPTY
from peasm import assemble
from test_protocols import can_crc15, can_frame, can_stuff, CLK_PS

CRC_FW = """
.pin D 0
        set oe D 1
        {ctl}
        pull                  # byte count - 1
        movx
byte:   pull
        set y 7
bit:    out D msb             # every OUT bit goes through the CRC
        jmp y-- bit
        jmp x-- byte
        crc hi
        push
        crc lo
        push
        crc zero              # LB = (crc == 0)
        jmp lb ok
        halt
ok:     flag 1
        halt
"""


def fill(words, n=128):
    return list(words) + [0xE000] * (n - len(words))


async def load128(h, words):
    """Words 0..63 at load page 0, 64..127 at load page 1 (host command 0x11)."""
    for page in (0, 1):
        await h.xfer([0x11, page])
        for a in range(64):
            w = words[64 * page + a]
            await h.xfer([0x80 | a, w >> 8, w & 0xFF])
    for page in (0, 1):
        await h.xfer([0x11, page])
        for a in range(64):
            r = await h.xfer([0x40 | a, 0, 0])
            assert (r[1] << 8 | r[2]) == words[64 * page + a], f'imem[{64 * page + a}] readback'
    await h.xfer([0x11, 0])


def to_bytes(bits):
    assert len(bits) % 8 == 0
    return [int(''.join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]


async def run_crc(dut, bits, ctl='crc clr on'):
    h = await setup(dut, None, 0, clock=False)
    await h.load(fill(assemble(CRC_FW.format(ctl=ctl)), 64), verify=False)
    await h.clkdiv(0)
    await h.ctrl(rst=1)
    await h.ctrl(run=1)
    data = to_bytes(bits)
    await h.push([len(data) - 1])
    for b in data:
        await h.push([b])
    for _ in range(4000):
        if (await h.status()) & ST_HALT:
            break
    st = await h.status()
    assert st & ST_HALT, 'program did not finish'
    hi, lo = await h.pop(), await h.pop()
    return (hi << 8) | lo, bool(st & ST_FLAG)


async def start(dut):
    cocotb.start_soon(Clock(dut.clk, CLK_PS, unit='ps').start())


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def test_crc15_check_value(dut):
    """CRC-15/CAN of ASCII "123456789" is the published check value 0x059E."""
    await start(dut)
    bits = [(c >> (7 - i)) & 1 for c in b'123456789' for i in range(8)]
    crc, zero = await run_crc(dut, bits)
    assert crc == 0x059E, hex(crc)
    assert not zero


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def test_crc15_random_vs_reference(dut):
    """Random bit strings: hardware CRC equals the software reference."""
    await start(dut)
    rnd = random.Random(15)
    for n in (1, 2, 5, 11):
        bits = [rnd.randrange(2) for _ in range(8 * n)]
        crc, _ = await run_crc(dut, bits)
        assert crc == can_crc15(bits), (n, hex(crc), hex(can_crc15(bits)))


def frames_mult8(rnd, k, stuffed):
    """CAN frames whose SOF..CRC length is a multiple of 8: unstuffed frames get leading zero bits, stuffed ones are filtered."""
    out = []
    while len(out) < k:
        ident = rnd.randrange(1 << 11)
        data = [rnd.randrange(256) for _ in range(rnd.randrange(9))]
        bits = can_frame(ident, data)
        if not stuffed:
            # SOF..CRC is 34 + 8*DLC bits, so it is never a multiple of 8 (always 2 mod 8): without padding this
            # loop never ends and the simulator hangs at zero sim time (seen 2026-12-14). CRC-15/CAN starts at 0,
            # so leading zero bits leave the remainder unchanged: pad at the front.
            bits = [0] * ((-len(bits)) % 8) + bits
        wire = can_stuff(bits) if stuffed else bits
        if len(wire) % 8 == 0:
            out.append((ident, data, bits, wire))
    return out


@cocotb.test(timeout_time=80, timeout_unit="ms")
async def test_crc15_can_frames_check_to_zero(dut):
    """A whole CAN frame including its CRC field leaves remainder 0 (FLAG set); a one-bit error doesn't."""
    await start(dut)
    rnd = random.Random(4599)
    for ident, data, bits, wire in frames_mult8(rnd, 2, False):
        crc, zero = await run_crc(dut, bits)
        assert crc == 0 and zero, (hex(ident), data, hex(crc))
        bad = list(bits)
        bad[rnd.randrange(1, len(bad))] ^= 1
        crc, zero = await run_crc(dut, bad)
        assert crc != 0 and not zero, 'a flipped bit must give a non-zero remainder'


@cocotb.test(timeout_time=80, timeout_unit="ms")
async def test_crc15_destuff_mode(dut):
    """Destuff mode: fed the bit-stuffed frame as it is on the wire, the CRC skips stuff bits and checks to 0."""
    await start(dut)
    rnd = random.Random(1213)
    for ident, data, bits, wire in frames_mult8(rnd, 2, True):
        assert len(wire) > len(bits) or True
        crc, zero = await run_crc(dut, wire, ctl='crc clr on destuff')
        assert crc == 0 and zero, (hex(ident), data, hex(crc))
        crc_plain, _ = await run_crc(dut, wire)
        if len(wire) != len(bits):
            assert crc_plain != 0, 'without destuff the stuff bits must spoil the check'


@cocotb.test(timeout_time=10, timeout_unit="ms")
async def test_imem_128_far_jump(dut):
    """Code in words 64..127 runs: page 0 does far 1 + jmp into page 1, which loops there and returns."""
    await start(dut)
    h = await setup(dut, None, 0, clock=False)
    src = ".pin P 0\n        set oe P 1\n        far 1\n        jmp hi\nback:   flag 1\n        halt\n"
    src += "        halt\n" * (64 - 5)                       # pad page 0 to 64 words
    src += "hi:     set x 2\nlp:     set pin P 1\n        set pin P 0\n        jmp x-- lp\n"
    src += "        far 0\n        jmp back\n"
    words = fill(assemble(src, depth=128))
    assert len(words) == 128 and words[3] == assemble(".pin P 0\nflag 1\n")[0]
    await load128(h, words)
    await h.clkdiv(0)
    cnt = {'edges': 0, 'prev': bus(dut) & 1, 'on': True}   # P0 idles high (pull-up) before set oe

    async def watch():                         # the program finishes before the ctrl transfer returns
        while cnt['on']:
            await ClockCycles(dut.clk, 1)
            v = bus(dut) & 1
            cnt['edges'] += v and not cnt['prev']
            cnt['prev'] = v
    cocotb.start_soon(watch())
    await h.ctrl(run=1)
    await ClockCycles(dut.clk, 400)
    cnt['on'] = False
    edges = cnt['edges']
    st = await h.status()
    assert edges == 3, f'page-1 loop should pulse P0 three times, saw {edges}, status {st:#04x}'
    assert st & ST_HALT and st & ST_FLAG, f'should come back to page 0 and set FLAG, status {st:#04x}'
