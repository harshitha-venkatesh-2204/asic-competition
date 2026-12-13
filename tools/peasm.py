#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Assembler for the protocol-engine ISA (see src/pe_core.v for encoding).

Syntax, one instruction per line, '#' comments, 'label:' lines, optional '[n]' delay (0..15):
  jmp [cond] label      cond: !x  x--  !y  y--  lb  txe  !txe
  wait 0|1 PIN          in PIN [msb]        out PIN [msb] [od]
  set pin|oe PIN 0|1    set x|y IMM(0..127)
  pull push nop halt clrisr movx movy movosr   flag 0|1
Checker/fuzzer (op6):
  expect PIN 0|1 CODE   violation CODE (1..7) if PIN != level; lb <= PIN
  tst PIN               lb <= PIN (an expect with code 0: never a violation)
  within PIN 0|1 CODE   wait for PIN==level, at most Y stalled ticks, else violation CODE (0 = silent)
  viol CODE             unconditional violation, CODE 1..63
  fuzz P [KIND]         corrupt following pin writes with probability P/16 (P 0..15); KIND:
                        flip (default, OUT bits), flipx (OUT + SET pin: start/stop bits),
                        drop (OUT releases the pin), glitch (inverted for 1 tick, OUT + SET pin)
PIN is 0..7 or a name given with '.pin NAME N'.
"""
import re, sys

OPS = dict(jmp=0, wait=1, in_=2, out=3, set=4, misc=5, nop=6, halt=7)
CONDS = {'': 0, '!x': 1, 'x--': 2, '!y': 3, 'y--': 4, 'lb': 5, 'txe': 6, '!txe': 7}
MISC = dict(pull=0, push=1, flag=2, mnop=3, movx=4, movy=5, clrisr=6, movosr=7)

class AsmError(Exception):
    pass

def assemble(src, depth=64, labels_out=None):
    pins, labels, lines = {}, {}, []
    for n, raw in enumerate(src.splitlines(), 1):
        line = raw.split('#')[0].strip()
        if not line:
            continue
        m = re.match(r'^\.pin\s+(\w+)\s+(\d)$', line)
        if m:
            pins[m.group(1)] = int(m.group(2)); continue
        m = re.match(r'^(\w+):\s*(.*)$', line)
        if m:
            labels[m.group(1)] = len(lines); line = m.group(2)
            if not line:
                continue
        lines.append((n, line))
    if len(lines) > depth:
        raise AsmError(f'program has {len(lines)} words, imem holds {depth}')

    def pin(t, n):
        v = pins.get(t, t)
        try:
            v = int(v)
        except ValueError:
            raise AsmError(f'line {n}: unknown pin {t}')
        if not 0 <= v <= 7:
            raise AsmError(f'line {n}: pin out of range')
        return v

    def num(t, n, lo, hi):
        try:
            v = int(t, 0)
        except ValueError:
            raise AsmError(f'line {n}: bad number {t}')
        if not lo <= v <= hi:
            raise AsmError(f'line {n}: {v} not in {lo}..{hi}')
        return v

    words, farp = [], None
    for n, line in lines:
        d = 0
        m = re.search(r'\[(\d+)\]\s*$', line)
        if m:
            d = num(m.group(1), n, 0, 15); line = line[:m.start()].strip()
        t = line.split()
        o, a = t[0].lower(), t[1:]
        if o == 'jmp':
            cond = a[0] if len(a) == 2 else ''
            if cond not in CONDS or not a:
                raise AsmError(f'line {n}: bad jmp')
            tgt = a[-1]
            if tgt not in labels:
                raise AsmError(f'line {n}: unknown label {tgt}')
            want = farp if farp is not None else len(words) >> 6
            if labels[tgt] >> 6 != want:      # Dec 2026: jmp only reaches its own 64-word page unless 'far' set it
                raise AsmError(f'line {n}: jmp to {tgt} (word {labels[tgt]}) leaves page {want}; put far {labels[tgt] >> 6} first')
            farp = None
            op, arg = 0, (CONDS[cond] << 6) | (labels[tgt] & 63)
        elif o == 'wait':
            op, arg = 1, (num(a[0], n, 0, 1) << 8) | pin(a[1], n)
        elif o == 'in':
            op, arg = 2, (('msb' in a[1:]) << 3) | pin(a[0], n)
        elif o == 'out':
            op, arg = 3, (('od' in a[1:]) << 4) | (('msb' in a[1:]) << 3) | pin(a[0], n)
        elif o == 'set':
            if a[0] in ('pin', 'oe'):
                op, arg = 4, ((0 if a[0] == 'pin' else 1) << 7) | (num(a[2], n, 0, 1) << 3) | pin(a[1], n)
            elif a[0] in ('x', 'y'):
                op, arg = 4, ((2 if a[0] == 'x' else 3) << 7) | num(a[1], n, 0, 127)
            else:
                raise AsmError(f'line {n}: bad set')
        elif o in MISC and o != 'mnop':
            arg = MISC[o] << 6
            if o == 'flag':
                arg |= num(a[0], n, 0, 1)
            op = 5
        elif o in ('expect', 'within'):
            if len(a) != 3:
                raise AsmError(f'line {n}: {o} PIN LEVEL CODE')
            c = num(a[2], n, 1 if o == 'expect' else 0, 7)
            op, arg = 6, ((1 if o == 'expect' else 2) << 7) | (num(a[1], n, 0, 1) << 6) | (c << 3) | pin(a[0], n)
        elif o == 'tst':
            op, arg = 6, (1 << 7) | pin(a[0], n)
        elif o == 'viol':
            op, arg = 6, (3 << 7) | num(a[0], n, 1, 63)
        elif o == 'fuzz':
            kinds = {'flip': 0, 'flipx': 1, 'drop': 2, 'glitch': 3}
            k = 0
            if len(a) > 1:
                if a[1].lower() not in kinds:
                    raise SystemExit(f'line {n}: fuzz kind must be one of {list(kinds)}')
                k = kinds[a[1].lower()]
            op, arg = 6, (3 << 7) | (1 << 6) | (k << 4) | num(a[0], n, 0, 15)
        elif o == 'crc':                      # Dec 2026: crc [clr] [on] [destuff] | crc hi | crc lo | crc zero
            ws = [w.lower() for w in a]
            if ws in (['hi'], ['lo'], ['zero']):
                arg = (3 << 6) | (2 << 4) | {'hi': 0, 'lo': 1, 'zero': 2}[ws[0]]
            else:
                if not set(ws) <= {'clr', 'on', 'off', 'destuff'} or not ws:
                    raise AsmError(f'line {n}: crc [clr] [on|off] [destuff] | crc hi|lo|zero')
                arg = (3 << 6) | (1 << 4) | (('destuff' in ws) << 2) | (('on' in ws) << 1) | ('clr' in ws)
            op = 5
        elif o == 'far':                      # Dec 2026: the next jmp goes to page P (words 64P..64P+63)
            farp = num(a[0], n, 0, 1)
            op, arg = 5, (3 << 6) | (3 << 4) | farp
        elif o == 'nop':
            op, arg = 6, 0
        elif o == 'halt':
            op, arg = 7, 0
        else:
            raise AsmError(f'line {n}: unknown op {o}')
        words.append((op << 13) | (d << 9) | arg)
    if labels_out is not None:
        labels_out.update(labels)
    return words

if __name__ == '__main__':
    for i, w in enumerate(assemble(open(sys.argv[1]).read())):
        print(f'{i:02d}: {w:04x}')
