#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Reachability control for SET=endcount of can_tx_eof_equiv.py (2026-12-05).

A mutant that gives the same output might only be one whose line never runs. This runs the same
scenarios with `set y 6` -> 0 at line 36 (lost on bits 1-7), line 55 (lost on bit 8) and line 63
(ACK slot) on one legal end-of-frame pattern per scenario. With Y = 0 the first recessive bit
ends the frame, so each mutant must change the host-visible output in every scenario that runs
its line. usage: SET=endcount python3 tools/can_tx_endcount_reach.py"""
import os, sys
os.environ['SET'] = 'endcount'
sys.argv = sys.argv[:1] + [os.path.join(os.path.dirname(__file__), '..', 'build_eofeq_reach')]
sys.path.insert(0, os.path.dirname(__file__))
import can_tx_eof_equiv as m
from peasm import assemble
V = [('golden', m.src)] + [(f'L{ln} set y 6 -> 0', m.edit(ln, 'set y 6', 'set y 0')) for ln in (36, 55, 63)]
m.VARIANTS, m.NC = V, len(V)
m.progs = [(lambda w: w + [0xE000] * (64 - len(w)))(assemble('\n'.join(ml))) for _, ml in V]
LEGAL = [1] * 12                                     # unACKed, all recessive: legal
ACKED = [0] + [1] * 11                               # ACKed, rest recessive: legal
part = [r for r in m.recs if r[3] in (LEGAL, ACKED)]
out = m.run_shard(0, part)
for (kind, c, w, pat, _), r in zip(part, out):
    lb = m.LOST_INFO.get(str((c, w)), '-')
    diffs = ['same' if r['bytes'][k] == r['bytes'][0] and r['end'][0][m.NC - 1 - k] == r['end'][0][m.NC - 1] else 'DIFF'
             for k in range(1, m.NC)]
    print(kind, hex(c[0]), 'winner', w and hex(w[0]), 'lost bit', lb, 'ACK', pat[0] == 0, ' '.join(diffs))
