#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""ISA-semantics facts per program location (2026-11-14). Deterministic template, NO LLM, src='isa'.

For every instruction word at pc p of the GOLDEN program, instantiate what the ISA says that instruction
does when it executes, using the previous-cycle operand registers added to deep_cert.AUX (f_px, f_py,
f_pin, f_plb, f_ptxe, f_pvv, f_pvclr, f_psr). "p executed last cycle" is
    E(p) = f_pv && !f_psr && f_ppc == p && f_pdly == 0 && c_pc != p
(pc only leaves p when p executes with dly==0 and no stall). Templates:
  jmp c L     : E(p) -> c_pc == (cond(prev) ? L : p+1)            (branch outcome)
  wait v P    : f_ppc==p && f_pdly==0 && f_pin[P]!=v -> c_pc==p     (stall)   and E(p) -> f_pin[P]==v
  in/tst/exp  : E(p) -> c_lb == f_pin[P]
  expect/within v P code!=0 : E(p) && f_pin[P]!=v && !f_pvclr -> viol_valid
  expect v P code : E(p) && f_pin[P]==v && !f_pvv && !f_pvclr -> !viol_valid
  set pin/oe/x/y : E(p) -> c_out[P]==v / c_oe[P]==v / c_x==imm / c_y==imm
  any (no jmp-taken) : E(p) -> c_dly == delay field of p
Every candidate is a hypothesis: it is only used if PROVED (BMC 12 + k-induction) on the golden program.
This is close to an instruction-level reference model, so kills by these facts are reported as NON-LLM
and separately (src 'isa'); they never count toward LLM-unique.
usage: isa_mine.py PROG...   -> formal/pc_deep/new/<prog>_isa.json"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import deep_cert, pcprove

R = pcprove.R
COND = {0: '1', 1: 'f_px == 0', 2: 'f_px != 0', 3: 'f_py == 0', 4: 'f_py != 0', 5: 'f_plb', 6: 'f_ptxe', 7: '!f_ptxe'}


def cands(words):
    F = []
    for p, w in enumerate(words):
        op, d, a = w >> 13, (w >> 9) & 15, w & 511
        E = f"(f_pv && !f_psr && f_ppc == 6'd{p} && f_pdly == 0 && c_pc != 6'd{p})"
        nx = (p + 1) % 64
        add = lambda k, e: F.append(dict(id=f'isa_pc{p}_{k}', src='isa', expr=e))
        if op == 0:
            c, L = (a >> 6) & 7, a & 63
            add('br', f"!{E} || c_pc == (({COND[c]}) ? 6'd{L} : 6'd{nx})")
            if c == 2: add('xdec', f"!{E} || f_px == 0 || c_x == f_px - 8'd1")
            if c == 4: add('ydec', f"!{E} || f_py == 0 || c_y == f_py - 8'd1")
        if op == 1:
            v, P = (a >> 8) & 1, a & 7
            add('wstall', f"!(f_pv && !f_psr && f_ppc == 6'd{p} && f_pdly == 0 && f_pin[{P}] != 1'b{v}) || c_pc == 6'd{p}")
            add('wexit', f"!{E} || (f_pin[{P}] == 1'b{v} && c_lb == 1'b{v})")
        if op == 2:
            add('lb', f"!{E} || c_lb == f_pin[{a & 7}]")
        if op == 6:
            cs, v, code, P = (a >> 7) & 3, (a >> 6) & 1, (a >> 3) & 7, a & 7
            if cs in (1, 2):
                add('lb', f"!{E} || c_lb == f_pin[{P}]")
                if code: add('viol', f"!({E} && f_pin[{P}] != 1'b{v} && !f_pvclr) || viol_valid")
            if cs == 1:
                add('noviol', f"!({E} && f_pin[{P}] == 1'b{v} && !f_pvv && !f_pvclr) || !viol_valid")
        if op == 4:
            k, P, b = (a >> 7) & 3, a & 7, (a >> 3) & 1
            if k == 0: add('pin', f"!{E} || c_out[{P}] == 1'b{b}")
            if k == 1: add('oe', f"!{E} || c_oe[{P}] == 1'b{b}")
            if k == 2: add('x', f"!{E} || c_x == 8'd{a & 127}")
            if k == 3: add('y', f"!{E} || c_y == 8'd{a & 127}")
        if op != 7:
            tk = f"c_pc == 6'd{nx}" if op == 0 else '1'
            add('dly', f"!({E} && {tk}) || c_dly == 4'd{d}")
    return F


if __name__ == '__main__':
    for prog in sys.argv[1:]:
        w = pcprove.assemble((R / 'firmware' / f'{prog}.pe').read_text())
        res = deep_cert.prove_new(prog, cands(w), 'isa')
        from collections import Counter
        print(prog, len(res), dict(Counter(r['status'] for r in res)), flush=True)
