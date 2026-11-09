#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Deterministic post-`set` entry-constant fact miner (2026-11-06).

Scans firmware for `set x V` / `set y V` (op4, dest X/Y) and emits the entry fact
  !(c_pc == K && f_ppc == J) || c_{x|y} == V
where J is the set pc and K is the fall-through successor (J+1). These are the same
shape as the hand facts that killed chk_i2c pc7_const+1 and chk_spi_mode0 pc3_const+1.

src=postset (NON-LLM). Honest: template kills from this miner are NOT LLM-unique.
Also prints a few-shot hint block usable by tools/llm_surv.py.

usage:
  postset_mine.py [--prove] PROG...
out (with --prove): formal/pc_deep/new/<prog>_postset.json
"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import pcprove
import deep_cert as dc

R = pcprove.R


def find_sets(words):
    """Yield (pc, reg_name, value) for every set x/y in the program."""
    out = []
    for pc, w in enumerate(words):
        op, a = w >> 13, w & 511
        if op == 4 and (a >> 7) in (2, 3):
            reg = 'c_x' if (a >> 7) == 2 else 'c_y'
            out.append((pc, reg, a & 127))
    return out


def candidates(words):
    """Entry-constant facts after each set x/y (successor = pc+1)."""
    facts = []
    for pc, reg, val in find_sets(words):
        nxt = (pc + 1) & 63
        if nxt >= len(words):
            continue
        rid = f'ps_{reg[-1]}{val}_after_pc{pc}'
        expr = f'!(c_pc == {nxt} && f_ppc == {pc}) || {reg} == {val}'
        facts.append(dict(id=rid, expr=expr, src='postset', kind='entry_after_set',
                          set_pc=pc, next_pc=nxt, reg=reg, val=val))
    return facts


def hint_block(words, listing_rows=None):
    """Human-readable few-shot / seed block for the LLM prompt (no mutant ids)."""
    sets = find_sets(words)
    if not sets:
        return '(no set x/y instructions in this program)'
    lines = ['Post-set entry-constant pattern (ALWAYS true on the REAL program after `set`):']
    lines.append('  Shape: !(c_pc == K && f_ppc == J) || c_x == V   or   ... || c_y == V')
    lines.append('  Meaning: when pc K is entered from the set at pc J, the counter holds V.')
    lines.append('  Held-out style examples of the shape (different programs; do NOT copy pc numbers blindly):')
    lines.append('    after `set y 0` at some pc J with successor K:  !(c_pc == K && f_ppc == J) || c_y == 0')
    lines.append('    after `set x 0` at some pc J with successor K:  !(c_pc == K && f_ppc == J) || c_x == 0')
    lines.append('  Sets in THIS program (use these J/K/V; prefer proposing the matching entry fact):')
    for pc, reg, val in sets:
        nxt = (pc + 1) & 63
        lines.append(f'    pc {pc}: set {reg[-1]} {val}  -> candidate  !(c_pc == {nxt} && f_ppc == {pc}) || {reg} == {val}')
    return '\n'.join(lines)


def main():
    a = sys.argv[1:]
    prove = '--prove' in a
    if prove:
        a.remove('--prove')
    progs = a or ['chk_i2c', 'chk_spi_mode0', 'chk_uart', 'i2c_master', 'uart_tx', 'uart_rx', 'spi_mode0']
    for name in progs:
        src = (R / 'firmware' / f'{name}.pe').read_text()
        words = pcprove.assemble(src)
        cands = candidates(words)
        print(name, 'sets', find_sets(words), 'candidates', len(cands), flush=True)
        for c in cands:
            print(' ', c['id'], c['expr'], flush=True)
        print('HINT:\n' + hint_block(words), flush=True)
        if not prove:
            continue
        # prove on golden with deep_cert harness (aux regs)
        props = [dict(id=c['id'], expr=c['expr']) for c in cands]
        res = dc.prove_new(name, props, 'postset') if props else []
        kept = [dict(id=r['id'], expr=r['expr'], src='postset', status=r['status'], secs=r.get('secs'))
                for r in res if r['status'] == 'PROVED']
        print(name, 'PROVED', len(kept), '/', len(res), flush=True)
        # prove_new already wrote the file; rewrite with src=postset
        out = R / 'formal/pc_deep/new' / f'{name}_postset.json'
        out.write_text(json.dumps(kept, indent=1))


if __name__ == '__main__':
    main()
