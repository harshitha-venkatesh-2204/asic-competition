#!/usr/bin/env python3
"""Tabulate a counterexample of formal/fw_ps2_device_bidir_inhibit.sby (task cex_tx or cex_rx).
usage: ps2_inhibit_cex.py formal/fw_ps2_device_bidir_inhibit_cex_tx/engine_0/trace.vcd  -> markdown table"""
import sys
want = {'rst_n': 'rst_n', 'pc': 'pc', 'h': 'h', 'm_ia': 'm_ia', 'poe': 'poe', 'pins_in': 'pins_in', 'txe': 'txe', 'm_n': 'm_n'}
top = 'fw_ps2_device_bidir_inhibit'
ids, depth, cur, rows, t = {}, 0, {}, [], None
for line in open(sys.argv[1]):
    w = line.split()
    if not w: continue
    if w[0] == '$scope': depth += 1
    elif w[0] == '$upscope': depth -= 1
    elif w[0] == '$var' and depth == 1 and w[4] in want: ids[w[3]] = w[4]
    elif w[0][0] == '#':
        if t is not None and t % 10 == 0: rows.append(dict(cur))
        t = int(w[0][1:])
    elif w[0][0] == 'b' and w[1] in ids: cur[ids[w[1]]] = int(w[0][1:], 2)
    elif w[0][0] in '01' and w[0][1:] in ids: cur[ids[w[0][1:]]] = int(w[0][0])
print('| step | pc | TX FIFO non-empty | host inhibit h (age) | device drives CLK | device drives DATA | CLK line | DATA line |')
print('|---|---|---|---|---|---|---|---|')
for i, r in enumerate(rows):
    if not r.get('rst_n'): continue
    h = r['h']; age = f" ({r['m_ia'] + 1})" if h else ''
    print(f"| {i} | {r['pc']} | {'no' if r['txe'] else 'yes'} | {h}{age} | {(r['poe'] >> 6) & 1} | {(r['poe'] >> 7) & 1} "
          f"| {(r['pins_in'] >> 6) & 1} | {(r['pins_in'] >> 7) & 1} |")
