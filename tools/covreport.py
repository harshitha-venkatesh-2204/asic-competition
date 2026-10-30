#!/usr/bin/env python3
"""Summarise a Verilator coverage.dat (line + toggle points) per design file; tb excluded.
usage: covreport.py test/coverage.dat [--holes]"""
import re, sys, collections
d = open(sys.argv[1], encoding='latin1').read()
st = collections.defaultdict(lambda: [0, 0]); holes = []
for m in re.finditer(r"C '([^']*)' (\d+)", d):
    k = dict(x.split('\x02', 1) for x in m.group(1).split('\x01') if '\x02' in x)
    f = k.get('f', '').split('/')[-1]; page = k.get('page', '').split('/')[0]
    if f == 'tb.v': continue
    st[(f, page)][1] += 1
    if int(m.group(2)): st[(f, page)][0] += 1
    else: holes.append((f, k.get('l'), page, k.get('o')))
tot = collections.defaultdict(lambda: [0, 0])
print('| file | metric | covered | % |\n|---|---|---|---|')
for (f, p), (a, b) in sorted(st.items()):
    print(f'| {f} | {p[2:]} | {a}/{b} | {100*a/b:.1f} |'); tot[p][0] += a; tot[p][1] += b
for p, (a, b) in sorted(tot.items()): print(f'| **all RTL** | {p[2:]} | {a}/{b} | **{100*a/b:.1f}** |')
if '--holes' in sys.argv:
    for h in holes: print('hole:', *h)
