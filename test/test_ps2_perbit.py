# SPDX-License-Identifier: Apache-2.0
"""ps2_device_pb.pe (2026-12-14): PS/2 device with a per-bit host-inhibit check, in the 128-word imem of PR #67.
Simulation only. The PS/2 host models are the ones in test_protocols.py (Ps2Host checks every CLK phase is
30-50 us, DATA timing, framing and odd parity; Ps2HostTx sends host -> device commands)."""
import os
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles
from test import setup, bus, set_ext, ST_FLAG
from peasm import assemble
from test_protocols import Ps2Host, Ps2HostSender, ps2_pop2, PS2_CLK, PS2_DATA, CLK_NS, CLK_PS
from test_imem_crc import load128, fill

FW = os.environ.get('PS2PB_FW', os.path.join(os.path.dirname(__file__), '..', 'firmware', 'ps2_device_pb.pe'))
us = lambda t: round(t * 1000 / CLK_NS)


async def pb_setup(dut):
    cocotb.start_soon(Clock(dut.clk, CLK_PS, unit='ps').start())
    h = await setup(dut, None, 0, clock=False)
    await load128(h, fill(assemble(open(FW).read(), depth=128)))
    await h.clkdiv(479)                        # 10 us tick
    await h.ctrl(run=1)
    return h


@cocotb.test(timeout_time=40, timeout_unit="ms")
async def test_ps2_pb_scancodes(dut):
    """No inhibit: the same bytes go out with every CLK phase exactly 40 us, framing and parity correct."""
    h = await pb_setup(dut)
    host = Ps2Host(dut)
    cocotb.start_soon(host.run())
    data = [0x1C, 0xF0, 0x1C, 0x00, 0xFF, 0x5A]
    for b in data:
        await h.push([b])
        for _ in range(100):
            if len(host.bytes) > data.index(b) or (len(host.bytes) == len(data)):
                break
            await ClockCycles(dut.clk, us(200))
    for _ in range(50):
        if len(host.bytes) == len(data):
            break
        await ClockCycles(dut.clk, us(200))
    assert not host.errors, host.errors[:5]
    assert host.bytes == data, (host.bytes, data)
    assert host.highs == {40} and host.lows == {40}, (host.highs, host.lows)
    assert not (await h.status()) & ST_FLAG


async def falls(dut, n, limit_us=5000):
    """Wait for n falling CLK edges on the bus."""
    seen, prev = 0, 1
    for _ in range(us(limit_us)):
        await ClockCycles(dut.clk, 1)
        c = (bus(dut) >> PS2_CLK) & 1
        seen += prev and not c
        prev = c
        if seen == n:
            return
    assert False, f'only {seen} CLK falls'


@cocotb.test(timeout_time=40, timeout_unit="ms")
async def test_ps2_pb_inhibit_mid_frame(dut):
    """The host pulls CLK low after the device has clocked out 4 bits. Within one CLK phase the device must let
    go of DATA and CLK, stop clocking, and set FLAG. After the release the host clears FLAG and queues the byte
    again; it arrives intact and FLAG stays clear."""
    h = await pb_setup(dut)
    await h.push([0x5A])
    await falls(dut, 4)                        # start bit + 3 data bits sampled
    await ClockCycles(dut.clk, us(10))         # in the CLK low phase
    set_ext(dut, PS2_CLK, 0)                   # host inhibit, held 300 us
    await ClockCycles(dut.clk, us(100))        # one CLK phase (40 us) and margin
    for _ in range(20):
        oe = int(dut.uio_oe.value)
        assert not (oe >> PS2_DATA) & 1, 'device still drives DATA during inhibit'
        assert not (oe >> PS2_CLK) & 1, 'device still drives CLK during inhibit'
        await ClockCycles(dut.clk, us(10))
    assert (await h.status()) & ST_FLAG, 'FLAG not set after an aborted frame'
    host = Ps2Host(dut)                        # a fresh host model for the retry
    cocotb.start_soon(host.run())
    set_ext(dut, PS2_CLK, 1)                   # release
    await ClockCycles(dut.clk, us(100))
    await h.ctrl(run=1, clr=1)                 # the host clears the (sticky) status FLAG ...
    await h.push([0x5A])                       # ... and queues the byte again
    for _ in range(50):
        if host.bytes:
            break
        await ClockCycles(dut.clk, us(200))
    assert host.bytes == [0x5A] and not host.errors, (host.bytes, host.errors[:3])
    sts = []
    for _ in range(10):
        await ClockCycles(dut.clk, us(100))
        sts.append(await h.status())
    dut._log.info(f'status after delivery, every 100 us: {[hex(x) for x in sts]}; pins oe {int(dut.uio_oe.value):#04x}')
    assert not any(x & ST_FLAG for x in sts), f'FLAG set again although the retry was delivered: {[hex(x) for x in sts]}'


@cocotb.test(timeout_time=80, timeout_unit="ms")
async def test_ps2_pb_command_then_reply(dut):
    """The host -> device path, now in words 64 and up: the host sends 0xFF, 0xED, 0x02 (each ACKed, data and
    parity/stop status reach the MCU) and the MCU answers 0xFA (and 0xAA) as device -> host frames."""
    h = await pb_setup(dut)
    for cmd, reply in ((0xFF, [0xFA, 0xAA]), (0xED, [0xFA]), (0x02, [0xFA])):
        sender = Ps2HostSender(dut)
        assert await sender.send(cmd) and not sender.errors, sender.errors[:3]
        d, st = await ps2_pop2(h)
        assert d == cmd and st >> 6 == (1 << 1) | (1 - (bin(cmd).count('1') & 1)), (hex(d), bin(st))
        rx = Ps2Host(dut)
        task = cocotb.start_soon(rx.run())
        await h.push(reply)
        for _ in range(100):
            if len(rx.bytes) == len(reply):
                break
            await ClockCycles(dut.clk, us(100))
        await ClockCycles(dut.clk, us(200))
        task.cancel()
        assert rx.bytes == reply and not rx.errors, (rx.bytes, rx.errors[:3])
    assert not (await h.status()) & ST_FLAG
