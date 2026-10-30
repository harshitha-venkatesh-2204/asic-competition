# SPDX-License-Identifier: Apache-2.0
"""FPGA stand-in for the board demo: runs the unmodified demo/tt_demo.py (MicroPython) in a thread
against the simulated chip. machine.Pin is replaced by a shim whose reads/writes move the simulated
RP2040 GPIOs (each write lasts 4 chip clocks, so SCK stays <= clk/8 as on the board), time.sleep
becomes simulated time during which a USB host model enumerates the device. The UART output is
decoded from uio[0] and checked; the USB result printed by the demo is checked too."""
import importlib.util, os, sys, types
import cocotb
from cocotb._bridge import bridge, resume
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles
here = os.path.dirname(__file__)
sys.path.insert(0, here)
sys.path.insert(0, os.path.join(here, '..', 'demo'))
sys.path.insert(0, os.path.join(here, '..', 'tools'))
from test import setup, uart_decode            # noqa: E402
from test_usb import UsbHost, get_desc, DEV_DESC  # noqa: E402
import usbref as U                              # noqa: E402

MSG = b'Hello from ProtoEmu\r\n'


@cocotb.test(timeout_time=40, timeout_unit="ms")
async def test_tt_demo_end_to_end(dut):
    cocotb.start_soon(Clock(dut.clk, 20834, unit='ps').start())      # 48 MHz as on the board
    h = await setup(dut, None, 0, clock=False)
    pins = {0: 0, 1: 1, 2: 2, 3: 3, 4: 4}                            # GPIO -> ui_in bit (PIN_UI)
    log = []

    @resume
    async def gpio_write(n, v):
        h.ui = (h.ui & ~(1 << pins[n])) | ((v & 1) << pins[n])
        dut.ui_in.value = h.ui
        await ClockCycles(dut.clk, 4)

    @resume
    async def gpio_read(n):
        await ClockCycles(dut.clk, 1)
        return int(dut.uo_out.value) & 1

    class Pin:
        OUT, IN = 1, 0

        def __init__(self, n, mode, value=None):
            self.n = n
            if value is not None:
                gpio_write(n, value)

        def __call__(self, v=None):
            if v is None:
                return gpio_read(self.n)
            gpio_write(self.n, v)

    usb = {}

    @resume
    async def sleep(_s):                       # the PC enumerates while the demo waits
        u = UsbHost(dut, h, ls=False)
        await ClockCycles(dut.clk, 10)
        await u.bus_reset()
        usb['dev'] = await u.control_read(0, get_desc(1, 64))
        await u.control_nodata(0, [0, 5, 0x2A, 0, 0, 0, 0, 0])
        await u.control_nodata(42, [0, 9, 1, 0, 0, 0, 0, 0])

    @resume
    async def sleep_ms(ms):
        await ClockCycles(dut.clk, 48_000 * ms)

    sys.modules['machine'] = types.SimpleNamespace(Pin=Pin)
    spec = importlib.util.spec_from_file_location('tt_demo', os.path.join(here, '..', 'demo', 'tt_demo.py'))
    demo = importlib.util.module_from_spec(spec)
    demo.print = lambda *a: log.append(' '.join(str(x) for x in a))

    def run():
        spec.loader.exec_module(demo)          # __name__ != '__main__': defines only
        demo.time = types.SimpleNamespace(sleep=sleep, sleep_ms=sleep_ms)
        demo.demo_uart()
        return demo.demo_usb()

    rx = cocotb.start_soon(uart_decode(dut, 0, 8 * (48_000_000 // (8 * 115200)), len(MSG)))
    t = cocotb.start_soon(bridge(run)())
    got = await rx
    assert bytes(got) == MSG, bytes(got)
    res = await t
    for line in log:
        dut._log.info('demo: ' + line)
    assert usb['dev'] == DEV_DESC
    assert res[0] == 1 and res[1] == 42 and res[2] == 9, res
