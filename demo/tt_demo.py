# MicroPython demo for the Tiny Tapeout demo board (RP2040). NOT YET RUN ON HARDWARE (no chip exists).
# Drives the ProtoEmu host SPI port on ui[0..2] (HSCK, HCS_N, HMOSI), reads HMISO on uo[0],
# and ui[3]/ui[4] (USB mode / low speed). With the tt-micropython SDK you can instead write
# tt.ui_in / read tt.uo_out. Rehearsed end to end in simulation: test/test_demo.py runs this exact
# file against the RTL (or gate netlist) with a simulated machine.Pin, UART receiver and USB host.
from machine import Pin
import time
from fw_words import FW

# RP2040 GPIO numbers wired to the chip pins -- edit for your board.
PIN_UI = (0, 1, 2, 3, 4)   # GPIOs driving ui_in[0..4]: HSCK, HCS_N, HMOSI, USB mode, USB low-speed strap
PIN_UO0 = 5                # GPIO reading uo_out[0]: HMISO
SCK, CS, MOSI = Pin(PIN_UI[0], Pin.OUT, value=0), Pin(PIN_UI[1], Pin.OUT, value=1), Pin(PIN_UI[2], Pin.OUT, value=0)
USB_EN, USB_LS = Pin(PIN_UI[3], Pin.OUT, value=0), Pin(PIN_UI[4], Pin.OUT, value=0)
MISO = Pin(PIN_UO0, Pin.IN)
CLK_HZ = 48_000_000          # project clock (48 MHz so the USB full-speed device works)

def xfer(bs):                # one CS-low transaction, SPI mode 0, MSB first; SCK far below clk/8
    CS(0); rx = []
    for b in bs:
        r = 0
        for i in range(7, -1, -1):
            MOSI((b >> i) & 1); SCK(1); r = (r << 1) | MISO(); SCK(0)
        rx.append(r)
    CS(1); return rx

def load(name, clkdiv):
    words = FW[name]
    xfer([0x02, 0x02])                                    # stop + soft reset
    for a, w in enumerate(words):
        xfer([0x80 | a, w >> 8, w & 0xFF])
        hi, lo = xfer([0x40 | a, 0, 0])[1:]               # read back and verify
        assert (hi << 8 | lo) == w, 'imem readback mismatch at %d' % a
    xfer([0x01, clkdiv >> 8, clkdiv & 0xFF]); xfer([0x02, 0x01])   # set divider, run
    print(name, 'loaded,', len(words), 'words, clkdiv', clkdiv)

def status(): return xfer([0x05, 0])[1]

def demo_uart(baud=115200, msg=b'Hello from ProtoEmu\r\n'):   # watch uio[0] with a USB-UART adapter
    load('uart_tx', CLK_HZ // (8 * baud) - 1)
    for c in msg:
        while status() & 0x10: pass                       # TX FIFO full
        xfer([0x03, c])
    while not status() & 0x08: pass                       # TX FIFO drained by the engine
    time.sleep_ms(1)                                      # last character leaves the shifter

def demo_usb():               # plug D+/D-/pull-up (uio[0..2]) into a PC via 22R series resistors
    USB_EN(1); time.sleep(2)
    cfg_addr, req, pkts = xfer([0x06, 0])[1], xfer([0x07, 0])[1], xfer([0x08, 0])[1]
    print('USB configured=%d address=%d last bRequest=%d good packets=%d' % (cfg_addr >> 7, cfg_addr & 0x7F, req, pkts))
    return cfg_addr >> 7, cfg_addr & 0x7F, req, pkts

if __name__ == '__main__':
    demo_uart()
    demo_usb()
