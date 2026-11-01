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
import sys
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

# ---------------- core step ----------------
def core_succ(c, exact, loop):
    pc, dly, out, oe, x, y, lb = c
    if dly: return [(pc, dly - 1, out, oe, x, y, lb)]
    w = words[pc]; op, idl, arg = w >> 13, (w >> 9) & 15, w & 511
    nx = (pc + 1) % N; pin = arg & 7; b = 1 << pin
    pv = ((out >> pin) & 1) if (exact and pin in loop) else U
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
        if exact and sub in (4, 5): raise SystemExit('exact mode cannot track movx/movy')
        go()
        if sub in (0, 1): R.append(c)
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
    mon = {'uart8e1': lambda: UartMon(), 'spi': lambda: SpiMon(int(sys.argv[4]))}[sys.argv[3]]()
loop = mon.loop if mon else set()
c0 = (0, 0, 0, 0, 0 if exact else U, 0 if exact else U, 0 if exact else U)
s0 = (c0, mon.init if mon else ())
seen = {s0}; todo = [s0]; halt = False
while todo:
    c, m = todo.pop()
    if mon: mon.check(m, c[2], c[3])
    for c2 in core_succ(c, exact, loop):
        if c2 == 'HALT': halt = True; continue
        s2 = (c2, mon.step(m, c[2], c[3]) if mon else ())
        if s2 not in seen: seen.add(s2); todo.append(s2)
    if exact:                       # soft reset at any clock (monitor resets too)
        s2 = (c0, mon.init)
        if s2 not in seen: seen.add(s2); todo.append(s2)
outf = hexf[:-4] + ('_xinv.vh' if exact else '_inv.vh')
with open(outf, 'w') as f:
    f.write(f'// generated by tools/fwinv.py {" ".join(sys.argv[2:])}: {len(seen)} states, halt reachable: {int(halt)}\n')
    f.write("wire f_inv = (c_halted && 1'b%d)\n" % int(halt))
    for c, m in sorted(seen, key=str):
        pc, d, o, e, x, y, l = c
        t = [f'c_pc == {pc}', f'c_dly == {d}', f"c_out == 8'h{o:02x}", f"c_oe == 8'h{e:02x}"]
        if exact:
            t += [f'c_x == {x}', f'c_y == {y}']
            if l != U: t.append(f'c_lb == {l}')
            t += [f'{n} == {v}' for (n, _), v in zip(mon.fields, m)]
        f.write('  || (!c_halted && ' + ' && '.join(t) + ')\n')
    f.write(';\n')
print(outf, len(seen), 'states;', 'HALT reachable' if halt else 'HALT unreachable;', 'monitor checks passed' if mon else '')
