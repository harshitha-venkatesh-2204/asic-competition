#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Invariant synthesis for pe_core firmware proofs (explicit-state abstract interpretation).

The firmware is fixed (ROM), so the reachable control state is small. We enumerate it in
Python, treating everything the environment controls (pin inputs, FIFO levels, data bits)
as nondeterministic, and emit the reachable set as a Verilog predicate `f_inv`. The proof
harness ASSERTS f_inv (it is never assumed), so a wrong/too-small set simply fails the
proof; a correct set is closed under the transition relation and makes k-induction
complete. The protocol monitor (written in Verilog in the harness) is mirrored here so its
registers become part of the state; the Python run also checks the monitor's properties,
which is an independent second check of the same claims.

  coarse : state = (pc, dly, pins_out, pins_oe)      x/y/lb unknown
  exact  : + x, y, lb (lb known only for loop-back pins), + monitor registers;
           every tick is one clock (the harness assumes run=1, clkdiv=0)
usage: fwinv.py <hex> [coarse | exact <monitor> [args]] -> <hex-stem>_inv.vh
"""
import os, sys
CUR_M = None
CUR_C = None
hexf = sys.argv[1]; mode = sys.argv[2] if len(sys.argv) > 2 else 'coarse'
words = [int(l, 16) for l in open(hexf) if l.strip()]
N = len(words)
U = '?'

# ---------------- monitors (mirrors of the Verilog in formal/fw_*.sv) ----------------
class UartMon:            # 8E1 frame checker, 8 clocks per bit, on pins_out[0]
    fields = [('m_on', 1), ('m_t', 7), ('m_par', 1), ('m_ptx', 1)]
    loop = {0}
    init = (0, 0, 0, 0)
    def step(self, m, out, oe):
        on, t, par, ptx = m; tx = out & 1
        if not on:
            if ptx and not tx: on, t, par = 1, 1, 0
        else:
            if t % 8 == 4 and 12 <= t <= 68: par ^= tx
            if t == 87: on, t = 0, 0
            else: t += 1
        return (on, t, par, tx)
    def check(self, m, out, oe):
        on, t, par, ptx = m; tx = out & 1
        if on:
            assert t % 8 == 0 or tx == ptx, 'TX changed inside a bit'
            assert t != 4 or tx == 0, 'start bit'
            assert t != 76 or tx == par, 'parity'
            assert t != 84 or tx == 1, 'stop bit'

class SpiMon:             # SCK=2 MOSI=3 CS=5, mode m
    def __init__(self, mode):
        self.cpol, self.cpha = mode >> 1, mode & 1
    fields = [('m_cnt', 4), ('m_pcs', 1), ('m_psck', 1), ('m_pmosi', 1)]
    loop = set()
    def sig(self, out, oe):
        cs = (out >> 5) & 1 if oe >> 5 & 1 else 1
        sck = (out >> 2) & 1 if oe >> 2 & 1 else self.cpol
        return cs, sck, (out >> 3) & 1
    @property
    def init(self): return (0, 1, self.cpol, 0)
    def step(self, m, out, oe):
        cnt, pcs, psck, pmosi = m; cs, sck, mosi = self.sig(out, oe)
        if pcs and not cs: cnt = 0
        elif not cs and psck == self.cpol and sck != self.cpol: cnt = min(cnt + 1, 15)
        return (cnt, cs, sck, mosi)
    def check(self, m, out, oe):
        cnt, pcs, psck, pmosi = m; cs, sck, mosi = self.sig(out, oe)
        idle = self.cpol
        if cs != pcs: assert sck == idle and psck == idle, 'CS moved with SCK active'
        if cs and not pcs: assert cnt == 8, f'frame had {cnt} clocks'
        if cs: assert sck == idle, 'SCK toggled with CS high'
        if not cs and not pcs and mosi != pmosi:
            assert sck == (1 - idle if self.cpha else idle), 'MOSI changed in wrong phase'

class Ws2812Mon:          # WS2812 bit-timing checker on pins_out[0], 1 tick per clock
    fields = [('m_p', 1), ('m_h', 3), ('m_l', 4), ('m_hl', 3), ('m_bi', 3)]
    loop = set()
    init = (0, 0, 0, 0, 0)
    def step(self, m, out, oe):
        p, h, l, hl, bi = m; d = out & 1
        if p and not d: hl, l, bi = h, 1, (bi + 1) % 8
        elif not p and d: h = 1
        elif d: h = min(h + 1, 7)
        else: l = min(l + 1, 15)
        return (d, h, l, hl, bi)
    def check(self, m, out, oe):
        p, h, l, hl, bi = m; d = out & 1
        if p and not d: assert h in (3, 6), f'high pulse {h} ticks'
        if not p and d and hl:
            if bi: assert hl + l == 10, f'bit period {hl + l} inside a byte'
            else: assert hl + l >= 10, f'bit period {hl + l} at a byte boundary'

class OneWireMon:         # 1-Wire master timing checker on P7 (open drain: driven low iff oe[7])
    # m_c counts the current low (exact, to 511) or release (saturates at the bound it is checked
    # against: 480 after a reset pulse, 10 after a slot); m_k = the last low was the reset pulse.
    # Scope: RX FIFO never full (assume !rx_full): a PUSH stall only lengthens a release.
    fields = [('m_p', 1), ('m_c', 9), ('m_k', 1)]
    loop = set()
    init = (0, 480, 1)              # after reset the line has been released 'forever'
    no_rx_full = True
    def step(self, m, out, oe):
        p, c, k = m; d = (oe >> 7) & 1
        if p != d:
            if p: k = 1 if c == 482 else 0
            c = 1
        elif d: c = min(c + 1, 511)
        else: c = min(c + 1, 480 if k else 10)
        return (d, c, k)
    def check(self, m, out, oe):
        p, c, k = m; d = (oe >> 7) & 1
        assert not (out >> 7) & 1, 'DQ driven high'
        if p and not d: assert c in (6, 60, 482), f'low pulse {c} ticks'
        if not p and d:
            assert c >= (480 if k else 10), f'release {c} ticks before the next low (after reset: {k})'

class Ps2Mon:             # PS/2 device->host frame checker; CLK = P6, DATA = P7, open drain
    # Observes what the device drives (line = 0 iff oe); the host never inhibits or drives DATA
    # (harness assumption), so both pins read back as !oe (od_loop).
    fields = [('m_pc', 1), ('m_pd', 1), ('m_t', 3), ('m_sd', 2), ('m_n', 4), ('m_par', 1)]
    loop = set()
    od_loop = {6, 7}
    init = (1, 1, 7, 3, 0, 0)
    @staticmethod
    def lines(oe):
        return 1 - ((oe >> 6) & 1), 1 - ((oe >> 7) & 1)
    def step(self, m, out, oe):
        pc, pd, t, sd, n, par = m; c, d = self.lines(oe)
        sd = 0 if d != pd else min(sd + 1, 3)
        if c != pc:
            t = 0
            if not c:                      # falling: host samples d
                if 1 <= n <= 8: par ^= d
                if n == 0: par = 0
                n = n + 1
            elif n == 11: n = 0
        else: t = min(t + 1, 7)
        return (c, d, t, sd, n, par)
    def check(self, m, out, oe):
        pc, pd, t, sd, n, par = m; c, d = self.lines(oe)
        assert not (out >> 6) & 1 and not (out >> 7) & 1, 'line driven high'
        if d != pd: assert c and pc and t >= 1, 'DATA changed outside mid-CLK-high'
        if pc and not c:
            assert sd >= 1, 'DATA changed in the tick before CLK fell'
            if 1 <= n <= 10: assert t + 1 == 4, f'CLK high {t + 1} ticks'
            if n == 0: assert d == 0, 'start bit'
            if n == 9: assert par ^ d == 1, 'odd parity'
            if n == 10: assert d == 1, 'stop bit'
        if not pc and c and 1 <= n <= 11: assert t + 1 == 4, f'CLK low {t + 1} ticks'

class Ps2BMon:            # PS/2 device, both directions; CLK = P6 (open drain, read back), DATA = P7
    # Device->host (TX) and host->device (RX) frames share the falling-edge counter m_n; a frame is
    # RX when the device is not driving DATA at its first falling edge. Environment: the host never
    # inhibits CLK during the proof (CLK reads back !oe), and may drive DATA low at any time EXCEPT
    # inside a TX frame (PS/2: the host aborts a device frame only by inhibiting CLK).
    fields = [('m_pc', 1), ('m_pd', 1), ('m_t', 3), ('m_sd', 2), ('m_n', 4), ('m_par', 1), ('m_rx', 1)]
    loop = set()
    od_loop = {6}
    no_rx_full = True           # harness assumes the RX FIFO is never full (host MCU drains it)
    init = (1, 1, 7, 3, 0, 0, 0)
    @staticmethod
    def lines(oe):              # what the device drives: 0 iff oe
        return 1 - ((oe >> 6) & 1), 1 - ((oe >> 7) & 1)
    @staticmethod
    def pin_free(m, pin):       # may the host drive this pin now? (DATA, outside TX frames)
        return pin == 7 and not (m[4] >= 1 and m[6] == 0)
    def step(self, m, out, oe):
        pc, pd, t, sd, n, par, rx = m; c, d = self.lines(oe)
        sd = 0 if d != pd else min(sd + 1, 3)
        if c != pc:
            t = 0
            if not c:
                if 1 <= n <= 8: par ^= d
                if n == 0: par = 0; rx = d
                n = n + 1
            elif n == 11: n = 0
        else: t = min(t + 1, 7)
        return (c, d, t, sd, n, par, rx)
    def check(self, m, out, oe):
        pc, pd, t, sd, n, par, rx = m; c, d = self.lines(oe)
        assert not (out >> 6) & 1 and not (out >> 7) & 1, 'line driven high'
        assert not oe & 0x3F, 'only P6/P7 driven'
        if d != pd: assert c and pc and t >= 1, 'DATA changed outside mid-CLK-high'
        if rx and 1 <= n <= 9: assert d, 'device drove DATA during a host->device frame'
        if rx and n == 11: assert not d, 'ACK not held through the 11th clock'
        if pc and not c:
            if not rx or n == 0: assert sd >= 1, 'DATA changed in the tick before CLK fell'
            if 1 <= n <= 10: assert t + 1 == 4, f'CLK high {t + 1} ticks'
            if not rx and n == 9: assert par ^ d == 1, 'odd parity'
            if not rx and n == 10: assert d == 1, 'stop bit'
            if rx and n == 10: assert d == 0, 'no ACK at the 11th falling edge'
        if not pc and c and 1 <= n <= 11: assert t + 1 == 4, f'CLK low {t + 1} ticks'

class Ps2IMon(Ps2BMon):   # Ps2BMon + a host that may INHIBIT CLK (pull it low) outside device frames
    # h = host is pulling CLK low this tick; it may start, hold or end an inhibit whenever the monitor
    # sees no frame (m_n == 0) and must let go inside a frame (inhibits inside frames: out of scope).
    # m_ia = for how many ticks before this one the host has been inhibiting (saturates at 7).
    # CLK reads low iff the device drives it or h. At a frame's first falling edge (the device starts
    # driving CLK, m_n == 0) an inhibit in progress must be younger than A_TX / A_RX ticks.
    fields = Ps2BMon.fields + [('h', 1), ('m_ia', 3)]
    od_loop = set()
    init = Ps2BMon.init + (0, 0)
    suffix = 'inh'
    A_TX, A_RX, A_ST = 4, 6, 2       # the window bounds proved by formal/fw_ps2_device_bidir_inhibit.sby
    seen_age = {}
    @staticmethod
    def pin_free(m, pin): return Ps2BMon.pin_free(m, pin)
    @staticmethod
    def pin_read(m, pin, oe):
        if pin == 6: return 0 if (oe >> 6) & 1 or m[7] else 1
        return None
    def nxt_h(self, m):
        n, h, ia = m[4], m[7], m[8]
        return [(hr, min(ia + 1, 7) if h else 0) for hr in ((0, 1) if n == 0 else (0,))]
    def step_all(self, m, out, oe):
        b = Ps2BMon.step(self, m[:7], out, oe)
        return [b + x for x in self.nxt_h(m)]
    def soft(self, m):           # device soft reset: monitor restarts, the host keeps its own state
        return [Ps2BMon.init + x for x in self.nxt_h(m)]
    def check(self, m, out, oe):
        Ps2BMon.check(self, m[:7], out, oe)
        pc, pd, t, sd, n, par, rx, h, ia = m; c, d = self.lines(oe)
        if pc and not c and n == 0 and h:   # first falling edge while the host already holds CLK low
            k = 'tx' if not d else 'rx'
            self.seen_age[k] = max(self.seen_age.get(k, 0), ia + 1)
            assert ia + 1 <= (self.A_TX if k == 'tx' else self.A_RX), f'{k}: device clocked into a {ia + 1}-tick inhibit'
        if pd and not d and n == 0 and c and h:   # start bit appears while the host holds CLK low
            self.seen_age['start'] = max(self.seen_age.get('start', 0), ia + 1)
            assert ia + 1 <= self.A_ST, f'start bit driven into a {ia + 1}-tick inhibit'

class JtagMon:            # JTAG probe: TCK = P0, TMS = P1, TDI = P2 (push-pull), TDO = P3 (input)
    # m_pd = {oe, out} of TMS and TDI; m_t = ticks in the current TCK phase (saturates at 3);
    # m_sd = ticks since TMS/TDI last changed (saturates at 3); m_cd = TCK was driven.
    fields = [('m_pc', 1), ('m_pd', 4), ('m_t', 2), ('m_sd', 2), ('m_cd', 1)]
    loop = set()
    init = (0, 0, 3, 3, 0)
    @staticmethod
    def sig(out, oe):
        return (out & 1) if oe & 1 else 0, (((oe >> 1) & 3) << 2) | ((out >> 1) & 3)
    def step(self, m, out, oe):
        pc, pd, t, sd, cd = m; c, d = self.sig(out, oe)
        t = 0 if c != pc else min(t + 1, 3)
        sd = 0 if d != pd else min(sd + 1, 3)
        return (c, d, t, sd, cd | (oe & 1))
    def check(self, m, out, oe):
        pc, pd, t, sd, cd = m; c, d = self.sig(out, oe)
        assert not oe & 0xF8, 'only TCK/TMS/TDI driven (never TDO)'
        assert not cd or oe & 1, 'TCK released after start-up'
        if d != pd: assert not c and not pc, 'TMS/TDI changed while TCK high'
        if not pc and c:
            assert sd >= 1 and d == pd, 'TMS/TDI setup < 2 ticks'
            assert t >= 2, f'TCK low {t + 1} ticks'
        if pc and not c: assert t == 1, f'TCK high {t + 1} ticks'

class SwdMon:             # SWD probe: SWCLK = P0, SWDIO = P1 (push-pull or released)
    # m_pd = SWDIO drive state {oe, out}; m_t = ticks in the current SWCLK phase (saturates at 3);
    # m_r = k means the next SWCLK rising edge is the k-th since the probe released SWDIO (0 = not
    # counting); m_rd = the 6th was still released (a read data phase); m_cd = SWCLK was driven.
    fields = [('m_pc', 1), ('m_pd', 2), ('m_t', 2), ('m_r', 6), ('m_rd', 1), ('m_cd', 1)]
    loop = set()
    init = (1, 0, 3, 0, 0, 0)
    @staticmethod
    def sig(out, oe):
        return ((out & 1) if oe & 1 else 1), (((oe >> 1) & 1) << 1) | ((out >> 1) & 1)
    def step(self, m, out, oe):
        pc, pd, t, r, rd, cd = m; c, d = self.sig(out, oe)
        t = 0 if c != pc else min(t + 1, 3)
        if pd >> 1 and not d >> 1: r, rd = 1, 0             # release: start counting
        elif not pc and c and r:                          # r-th rising edge since the release
            if r == 6: rd = 1 - (d >> 1); r = 7 if rd else 0
            elif r < 38: r += 1
            else: r = 0
        return (c, d, t, r, rd, cd | (oe & 1))
    def check(self, m, out, oe):
        pc, pd, t, r, rd, cd = m; c, d = self.sig(out, oe)
        assert not oe & 0xFC, 'only P0/P1 driven'
        assert not cd or oe & 1, 'SWCLK released after start-up'
        if d != pd: assert not c and not pc, 'SWDIO changed while SWCLK high'
        if pc and not c: assert t >= 2, f'SWCLK high {t + 1} ticks'
        if not pc and c:
            assert t == 1, f'SWCLK low {t + 1} ticks'
            if 1 <= r <= 5: assert not d >> 1, f'SWDIO driven at rising edge {r} after release'
            if 7 <= r <= 38 and rd: assert not d >> 1, f'SWDIO driven in the read phase (edge {r})'

class CanTxMon:           # CAN transmitter: TXD = P0 (push-pull, read back), RXD = P1 (free: any bus)
    # m_ptx = TXD level last tick (released = recessive 1); m_on = a TXD edge has happened since the
    # (soft) reset; m_t = ticks since the last TXD edge, mod 16; m_lost = the engine has taken an
    # arbitration-lost branch (pc at label lostA/lostB, read from <hex stem>_labels.vh); m_end = it
    # has reached the ACK slot as transmitter (label ackslot). Once m_lost or m_end is set, the grid
    # tracking stops (one tick later) and TXD must stay recessive.
    # Host assumption (also in the harness): the TX FIFO is not empty at the mid-frame `pull` (label
    # more) and the RX FIFO is not full at `fpush`: the host keeps both FIFOs serviced.
    fields = [('m_ptx', 1), ('m_on', 1), ('m_t', 4), ('m_lost', 1), ('m_end', 1)]
    loop = {0}
    init = (1, 0, 0, 0, 0)
    def __init__(self):
        L = {}
        for l in open(hexf[:-4] + '_labels.vh'):
            t = l.split()
            if len(t) == 3: L[t[1][3:].lower()] = int(t[2])
        self.lost = {L['losta'], L['lostb']}
        self.nostall = {L['more'], L['fpush']}
        self.end = L['ackslot']
    @staticmethod
    def lvl(out, oe):
        return (out & 1) if oe & 1 else 1
    def step(self, m, out, oe):
        ptx, on, t, lost, end = m; v = self.lvl(out, oe)
        if lost or end: on, t = 0, 0
        elif v != ptx: on, t = 1, 0
        elif on: t = (t + 1) % 16
        here = CUR_C[1] == 0
        return (v, on, t, lost | int(CUR_C[0] in self.lost and here), end | int(CUR_C[0] == self.end and here))
    def check(self, m, out, oe):
        ptx, on, t, lost, end = m; v = self.lvl(out, oe)
        assert not oe & 0xFE, 'only TXD (P0) driven'
        if v != ptx and on: assert t == 15, f'TXD edge {t + 1} ticks after the previous one (not a multiple of 16)'
        if lost: assert v == 1, 'TXD dominant after arbitration was lost'
        if end: assert v == 1, 'TXD dominant after the CRC delimiter'

class CanRxMon:           # CAN listen-only receiver: RXD = P1 (free: any bus), no pin may be driven
    # Labels from <hex stem>_labels.vh: top (hard-sync WAIT), bit (the bus sample `in RXD`), eof, pad.
    # sync = the first tick after the WAIT completed (pc == top+1, m_on still 0); samp = the `in` at label bit executes;
    # got = the tick after it (lb = the sampled level); push = a PUSH instruction executes.
    # m_on = synced to a SOF edge in this frame; m_ph = ticks since the SOF edge was seen, mod 16;
    # m_k = bus samples since the sync (saturates at 2); m_g = ticks since the last bus sample
    # (saturates at 31); m_rc = consecutive recessive bus samples (saturates at 7); m_n = bits
    # (bus samples + pad fills) since the last push (saturates at 15). All clear while idle at top.
    # Host assumption (also in the harness): the RX FIFO is never full at a PUSH (the host pops).
    fields = [('m_on', 1), ('m_ph', 4), ('m_k', 2), ('m_g', 5), ('m_rc', 3), ('m_n', 4)]
    loop = set()
    init = (0, 0, 0, 0, 0, 0)
    def __init__(self):
        L = {}
        for l in open(hexf[:-4] + '_labels.vh'):
            t = l.split()
            if len(t) == 3: L[t[1][3:].lower()] = int(t[2])
        self.top, self.bit, self.eof, self.pad = L['top'], L['bit'], L['eof'], L['pad']
        self.pushes = {i for i, w in enumerate(words) if w >> 13 == 5 and (w >> 6) & 7 == 1}
        self.nostall = self.pushes
    def step(self, m, out, oe):
        on, ph, k, g, rc, n = m; pc, d, lb = CUR_C[0], CUR_C[1], CUR_C[6]
        if not os.environ.get('FWINV_NOCHECK'):
            assert oe == 0, 'a pin is driven (listen-only)'
            if pc == self.bit and d == 0:
                assert on and ph == 12, f'bus sample at phase {ph} (not 12 ticks after the SOF edge, mod 16)'
                assert k == 0 or g == 16, f'bus samples {g} ticks apart'
            if pc == self.eof and d == 0:
                assert rc == 7 or (k == 1 and rc == 1), f'end of frame after {rc} recessive samples'
            if pc in self.pushes and d == 0:
                assert n == 8, f'pushed a byte of {n} bits'
        if pc == self.top: return self.init
        if pc == self.top + 1 and not on: return (1, 2, 0, min(g + 1, 31), 0, 0)   # first tick after the WAIT
        ph = (ph + 1) % 16; g2 = min(g + 1, 31)
        if pc == self.bit and d == 0: k, g2, n = min(k + 1, 2), 1, min(n + 1, 15)
        if pc == self.bit + 1 and d == 0: rc = min(rc + 1, 7) if lb == 1 else 0
        if pc == self.pad and d == 0: n = min(n + 1, 15)
        if pc in self.pushes and d == 0: n = 0
        return (on, ph, k, g2, rc, n)
    def check(self, m, out, oe): pass

# ---------------- core step ----------------
def core_succ(c, exact, loop):
    pc, dly, out, oe, x, y, lb = c
    if dly: return [(pc, dly - 1, out, oe, x, y, lb)]
    w = words[pc]; op, idl, arg = w >> 13, (w >> 9) & 15, w & 511
    nx = (pc + 1) % N; pin = arg & 7; b = 1 << pin
    pv = ((out >> pin) & 1) if (exact and pin in loop) else U
    if exact and hasattr(mon, 'pin_free') and pin not in mon.od_loop:   # host-shared open-drain pin
        pv = 0 if (oe >> pin) & 1 else (U if mon.pin_free(CUR_M, pin) else 1)
    if exact and pin in getattr(mon, 'od_loop', ()):  # open-drain read-back: low iff driven
        pv = 0 if (oe >> pin) & 1 else 1
    if exact and hasattr(mon, 'pin_read') and mon.pin_read(CUR_M, pin, oe) is not None:  # monitor-modelled host
        pv = mon.pin_read(CUR_M, pin, oe)
    R = []
    def go(p=nx, o=out, e=oe, xx=x, yy=y, l=lb): R.append((p, idl, o, e, xx, yy, l))
    def both(v): return [0, 1] if v == U else [v]
    if op == 0:
        cond, addr = arg >> 6, arg & 63
        if not exact:
            go(addr)
            if cond: go()
            return R
        if cond == 0: go(addr)
        elif cond in (1, 2) and x == U: go(addr); go()
        elif cond in (3, 4) and y == U: go(addr); go()
        elif cond == 1: go(addr) if x == 0 else go()
        elif cond == 2: go(addr, xx=x - 1) if x != 0 else go()
        elif cond == 3: go(addr) if y == 0 else go()
        elif cond == 4: go(addr, yy=y - 1) if y != 0 else go()
        elif cond == 5:
            for v in both(lb): go(addr) if v else go()
        else: go(addr); go()
    elif op == 1:
        for v in both(pv):
            if v == (arg >> 8): go(l=v if exact else U)
            else: R.append(c)
    elif op == 2:
        for v in both(pv): go(l=v if exact else U)
    elif op == 3:
        if arg & 16: go(o=out & ~b, e=oe | b); go(o=out & ~b, e=oe & ~b)
        else: go(o=out | b, e=oe | b); go(o=out & ~b, e=oe | b)
    elif op == 4:
        d, v = arg >> 7, (arg >> 3) & 1
        if d == 0: go(o=(out | b) if v else (out & ~b))
        elif d == 1: go(e=(oe | b) if v else (oe & ~b))
        elif d == 2: go(xx=(arg & 127) if exact else U)
        else: go(yy=(arg & 127) if exact else U)
    elif op == 5:
        sub = arg >> 6
        if exact and sub == 4: go(xx=U)          # X/Y loaded from host data: not tracked (sound)
        elif exact and sub == 5: go(yy=U)
        else: go()
        if (sub == 0 or (sub == 1 and not getattr(mon, 'no_rx_full', False))) and pc not in getattr(mon, 'nostall', ()):
            R.append(c)
    elif op == 6:                   # CHK: EXPECT/TST (sub1), WITHIN (sub2), VIOL/FUZZ (sub3)
        sub, lvl = arg >> 7, (arg >> 6) & 1
        if sub in (1, 2):
            for v in both(pv):
                if sub == 2 and v != lvl and y != 0:          # WITHIN stalls, y--
                    R.append((pc, dly, out, oe, x, y - 1 if y != U else U, lb))
                    if y != U: continue
                go(l=v if exact else U)
        else: go()
    elif op == 7: R.append('HALT')
    else: go()
    return R

exact = mode == 'exact'
mon = None
if exact:
    mon = {'uart8e1': lambda: UartMon(), 'spi': lambda: SpiMon(int(sys.argv[4])), 'ws2812': lambda: Ws2812Mon(), 'onewire': lambda: OneWireMon(), 'ps2': lambda: Ps2Mon(), 'swd': lambda: SwdMon(), 'jtag': lambda: JtagMon(), 'ps2b': lambda: Ps2BMon(), 'ps2bi': lambda: Ps2IMon(), 'cantx': lambda: CanTxMon(), 'canrx': lambda: CanRxMon()}[sys.argv[3]]()
loop = mon.loop if mon else set()
c0 = (0, 0, 0, 0, 0 if exact else U, 0 if exact else U, 0 if exact else U)
s0 = (c0, mon.init if mon else ())
seen = {s0}; todo = [s0]; halt = False
while todo:
    c, m = todo.pop()
    if mon and not os.environ.get('FWINV_NOCHECK'):   # NOCHECK: reachable set only (negative controls)
        mon.check(m, c[2], c[3])
    CUR_M = m; CUR_C = c
    for c2 in core_succ(c, exact, loop):
        if c2 == 'HALT': halt = True; continue
        for m2 in (mon.step_all(m, c[2], c[3]) if hasattr(mon, 'step_all') else [mon.step(m, c[2], c[3]) if mon else ()]):
            s2 = (c2, m2)
            if s2 not in seen: seen.add(s2); todo.append(s2)
    if exact:                       # soft reset at any clock (monitor resets too)
        for m2 in (mon.soft(m) if hasattr(mon, 'soft') else [mon.init]):
            s2 = (c0, m2)
            if s2 not in seen: seen.add(s2); todo.append(s2)
outf = hexf[:-4] + (('_' + mon.suffix if hasattr(mon, 'suffix') else '') + '_xinv.vh' if exact else '_inv.vh')
if hasattr(mon, 'seen_age'): print('inhibit age at the first falling edge (max ticks):', mon.seen_age)
with open(outf, 'w') as f:
    f.write(f'// generated by tools/fwinv.py {" ".join(sys.argv[2:])}: {len(seen)} states, halt reachable: {int(halt)}\n')
    f.write("wire f_inv = (c_halted && 1'b%d)\n" % int(halt))
    for c, m in sorted(seen, key=str):
        pc, d, o, e, x, y, l = c
        t = [f'c_pc == {pc}', f'c_dly == {d}', f"c_out == 8'h{o:02x}", f"c_oe == 8'h{e:02x}"]
        if exact:
            t += [f'c_{n} == {v}' for n, v in (('x', x), ('y', y)) if v != U]
            if l != U: t.append(f'c_lb == {l}')
            t += [f'{n} == {v}' for (n, _), v in zip(mon.fields, m)]
        f.write('  || (!c_halted && ' + ' && '.join(t) + ')\n')
    f.write(';\n')
print(outf, len(seen), 'states;', 'HALT reachable' if halt else 'HALT unreachable;', 'monitor checks passed' if mon else '')
