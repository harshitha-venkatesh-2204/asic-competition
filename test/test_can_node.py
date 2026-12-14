# SPDX-License-Identifier: Apache-2.0
"""can_node.pe (2026-12-13): a CAN node that checks the CRC-15 with the PR #67 CRC unit and ACKs.
Simulation only. Frames come from the same ISO 11898-1 model as the other CAN tests (CanNode,
can_frame, can_stuff in test_protocols.py); the CRC reference is can_crc15(), not the RTL.
The model node does not ACK here (ack=False), so a dominant ACK slot can only come from the chip.
"""
import os
import random
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles
from test import setup, bus, ST_RX_EMPTY
from peasm import assemble
from test_protocols import CanNode, can_frame, can_stuff, CAN_BIT, CLK_PS
from test_imem_crc import load128, fill

FW = os.environ.get('CAN_NODE_FW', os.path.join(os.path.dirname(__file__), '..', 'firmware', 'can_node.pe'))


async def node_setup(dut):
    cocotb.start_soon(Clock(dut.clk, CLK_PS, unit='ps').start())
    h = await setup(dut, None, 0, clock=False)
    await load128(h, fill(assemble(open(FW).read(), depth=128)))
    await h.clkdiv(11)                     # 32 ticks per bit at 125 kbit/s
    await h.ctrl(run=1)
    node = CanNode(dut, ack=False)
    cocotb.start_soon(node.run())
    await ClockCycles(dut.clk, 4 * CAN_BIT)
    return h, node


async def send(h, node, ident, data, bad_crc=False):
    n = len(node.frames)
    node.send(ident, data, start='now')
    if bad_crc:
        node.tx = can_stuff(can_frame(ident, data, bad_crc=True)) + [1, 1, 1] + [1] * 7
    for _ in range(400):
        await ClockCycles(h.dut.clk, CAN_BIT)
        if len(node.frames) > n:
            break
    else:
        assert False, 'model node never finished the frame'
    await ClockCycles(h.dut.clk, 12 * CAN_BIT)       # error flag (if any), delimiter, intermission
    got = []
    while not (await h.status()) & ST_RX_EMPTY:
        got.append(await h.pop())
    return node.frames[-1], got


GOOD = [(0x123, [0x11, 0x22, 0x33, 0x44]), (0x000, [0x00] * 8), (0x7FF, [0xFF]), (0x555, []),
        (0x0F0, [0xF0, 0x0F, 0xAA, 0x55, 0x00, 0xFF, 0x80])]


def check_good(f, got, ident, data):
    assert f['crc_ok'] and f['ident'] == ident and f['data'] == list(data), f
    assert f['acked'], f'chip did not ACK 0x{ident:03x} {data}'
    assert got == [0x00], f'status bytes {got}'
    raw = f['raw']
    assert all(raw[f['end'] + 2:f['end'] + 10]), f'dominant bit after the ACK slot: {raw[f["end"]:]}'


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def test_can_node_acks_good_frames(dut):
    """Five frames (heavy stuffing both ways, 0 and 8 data bytes): ACK slot dominant, status 0x00."""
    h, node = await node_setup(dut)
    for ident, data in GOOD:
        f, got = await send(h, node, ident, data)
        check_good(f, got, ident, data)


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def test_can_node_random_frames(dut):
    """Random IDs, DLC 0..8 and data (fixed seed)."""
    h, node = await node_setup(dut)
    rng = random.Random(1213)
    for _ in range(5):
        ident, data = rng.randrange(2048), [rng.randrange(256) for _ in range(rng.randrange(9))]
        f, got = await send(h, node, ident, data)
        check_good(f, got, ident, data)


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def test_can_node_bad_crc_no_ack(dut):
    """Negative control: the same frames with one CRC bit flipped are not ACKed; status 0x01 and a
    6-bit error flag right after the ACK delimiter. A good frame afterwards is ACKed again."""
    h, node = await node_setup(dut)
    for ident, data in [(0x123, [0x11, 0x22, 0x33, 0x44]), (0x7FF, [0xFF]), (0x555, [])]:
        f, got = await send(h, node, ident, data, bad_crc=True)
        assert not f['crc_ok'] and not f['acked'], f'bad CRC frame 0x{ident:03x} was ACKed'
        assert got == [0x01], f'status bytes {got}'
        raw = f['raw']
        e = f['end'] + 3
        assert raw[f['end'] + 1] == 1 and raw[f['end'] + 2] == 1
        assert raw[e:e + 6] == [0] * 6, f'error flag: {raw[e:e + 8]}'
    f, got = await send(h, node, 0x321, [1, 2, 3])
    check_good(f, got, 0x321, [1, 2, 3])


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def test_can_node_stuff_error_flag(dut):
    """A frame with a missing stuff bit (six dominant bits in a row) gets a 6-bit error flag from the chip,
    starting at the next bit, no status byte, and the node takes a good frame afterwards."""
    h, node = await node_setup(dut)
    raw = can_stuff(can_frame(0x000, []))
    assert raw[:6] == [0, 0, 0, 0, 0, 1]          # SOF + 4 ID zeros, then the stuff bit
    raw[5] = 0                                     # stuff violation at raw bit 5
    lows, state = [], {'sof': None, 'prev': 1, 'start': None}

    async def watch():
        cyc = 0
        while True:
            await ClockCycles(dut.clk, 1)
            cyc += 1
            b = bus(dut)
            if state['sof'] is None and not (b >> 1) & 1:
                state['sof'] = cyc
            t = b & 1
            if t != state['prev']:
                if t == 0:
                    state['start'] = cyc
                else:
                    lows.append((state['start'], cyc))
                state['prev'] = t
    cocotb.start_soon(watch())
    node.send(0x000, [], start='now')
    node.tx = raw + [1, 1, 1] + [1] * 7
    for _ in range(60):
        await ClockCycles(dut.clk, CAN_BIT)
        if node.errors:
            node.tx = None                         # do not let the model retransmit
            break
    await ClockCycles(dut.clk, 20 * CAN_BIT)
    assert len(lows) == 1, f'chip TXD dominant intervals: {lows}'
    s, e = lows[0][0] - state['sof'], lows[0][1] - lows[0][0]
    assert abs(s - 6 * CAN_BIT) < CAN_BIT // 4, f'error flag starts {s / CAN_BIT:.2f} bits after SOF, expected 6'
    assert abs(e - 6 * CAN_BIT) < CAN_BIT // 4, f'error flag lasts {e / CAN_BIT:.2f} bits, expected 6'
    assert (await h.status()) & ST_RX_EMPTY, 'no status byte expected for a stuff error'
    node.errors.clear()
    f, got = await send(h, node, 0x321, [1, 2, 3])
    check_good(f, got, 0x321, [1, 2, 3])
