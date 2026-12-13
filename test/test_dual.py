# SPDX-License-Identifier: Apache-2.0
"""Two engines at once (engine 1 added 2026-12-13).

Engine 0 is the original core. Engine 1 is a second copy with its own program memory, FIFOs,
divider and run control. Host command 0x0F e picks which engine the per-engine commands reach;
0x10 m hands uio pins to engine 1 (bit i = pin i). Both reset to 0, which is the old chip.
Far-end models are the same independent ones the single-engine tests use.
"""
import os
import random
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles
from test import setup, bus, uart_decode, ST_TX_FULL, ST_TX_EMPTY, FW
from peasm import assemble
from test_protocols import Ws2812Chain, halt_fill, CLK_PS, CLK_NS


def fw_src(name, **pins):
    """Assemble a firmware file, optionally moving its .pin assignments (e.g. DIN=4)."""
    src = open(os.path.join(FW, name)).read()
    for nm, p in pins.items():
        lines = []
        for ln in src.splitlines():
            parts = ln.split()
            if len(parts) >= 3 and parts[0] == '.pin' and parts[1] == nm:
                ln = f'.pin {nm} {p}'
            lines.append(ln)
        src = '\n'.join(lines)
    return halt_fill(assemble(src))


async def sel(h, e):
    await h.xfer([0x0F, e])


async def owner(h, mask):
    await h.xfer([0x10, mask])


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def test_dual_uart_and_ws2812(dut):
    """UART TX on engine 0 (P0, 115200 baud) and a WS2812 chain on engine 1 (P4) at the same time."""
    cocotb.start_soon(Clock(dut.clk, CLK_PS, unit='ps').start())
    h = await setup(dut, None, 0, clock=False)
    uart_div = 51                                   # 48 MHz / (8 x 52) = 115,385 baud
    await sel(h, 0)
    await h.load(fw_src('uart_tx.pe'))
    await h.clkdiv(uart_div)
    await sel(h, 1)
    await h.load(fw_src('ws2812.pe', DIN=4))        # same firmware, data pin moved to P4
    await h.clkdiv(5)
    await owner(h, 0x10)
    await sel(h, 0)                                 # engine 0's program survived engine 1's load
    for a, w in enumerate(fw_src('uart_tx.pe')):
        r = await h.xfer([0x40 | a, 0, 0])
        assert (r[1] << 8 | r[2]) == w, f'engine 0 imem[{a}] changed'
    rnd = random.Random(1213)
    frame = [tuple(rnd.randrange(256) for _ in range(3)) for _ in range(8)]
    ws_bytes = [b for led in frame for b in led]
    text = [0x55, 0xA5, 0x00, 0xFF] + [rnd.randrange(256) for _ in range(4)]
    mon = cocotb.start_soon(uart_decode(dut, 0, 8 * (uart_div + 1), len(text)))
    await h.ctrl(run=1)                             # engine 0
    await sel(h, 1)
    await h.ctrl(run=1)                             # engine 1
    await ClockCycles(dut.clk, 100)                 # P4 floats high (test-bench pull-up) until engine 1 drives it
    assert (bus(dut) >> 4) & 1 == 0
    ws = Ws2812Chain(dut, 4, 8)
    cocotb.start_soon(ws.run())
    uq = list(text)
    while ws_bytes or uq:
        if ws_bytes:
            await sel(h, 1)
            while not ((await h.status()) & ST_TX_EMPTY):
                pass
            await h.push(ws_bytes[:4])
            ws_bytes = ws_bytes[4:]
        if uq:
            await sel(h, 0)
            if not ((await h.status()) & ST_TX_FULL):
                await h.push([uq.pop(0)])
    got = await mon
    await ClockCycles(dut.clk, int(300_000 / CLK_NS))   # WS2812 latch
    assert got == text, (got, text)
    assert not ws.errors, ws.errors[:5]
    assert ws.frames == [frame], ws.frames
    dut._log.info(f'UART on engine 0 sent {len(got)} bytes while engine 1 drove {len(frame)} LEDs')


@cocotb.test(timeout_time=5, timeout_unit="ms")
async def test_dual_pin_ownership(dut):
    """Engine 1 drives nothing until pins are handed to it, and then only those pins."""
    cocotb.start_soon(Clock(dut.clk, CLK_PS, unit='ps').start())
    h = await setup(dut, None, 0, clock=False)
    # engine 1: drive every pin high, then halt
    src = '\n'.join([f'        set pin {i} 1\n        set oe {i} 1' for i in range(8)]) + '\n        halt\n'
    src = ''.join(f'.pin P{i} {i}\n' for i in range(8)) + src.replace('set pin ', 'set pin P').replace('set oe ', 'set oe P')
    await sel(h, 1)
    await h.load(halt_fill(assemble(src)))
    await h.ctrl(run=1)
    await ClockCycles(dut.clk, 200)
    assert int(dut.uio_oe.value) == 0, f'owner mask 0: engine 1 must drive nothing, oe={int(dut.uio_oe.value):#04x}'
    await owner(h, 0xA5)
    await ClockCycles(dut.clk, 20)
    assert int(dut.uio_oe.value) == 0xA5, f'oe={int(dut.uio_oe.value):#04x}'
    assert int(dut.uio_out.value) & 0xA5 == 0xA5
    await owner(h, 0x00)
    await ClockCycles(dut.clk, 20)
    assert int(dut.uio_oe.value) == 0
    # engine 0's status is untouched by engine 1 halting
    await sel(h, 0)
    st0 = await h.status()
    await sel(h, 1)
    st1 = await h.status()
    assert st1 & 0x40 and not st0 & 0x40, (hex(st0), hex(st1))
