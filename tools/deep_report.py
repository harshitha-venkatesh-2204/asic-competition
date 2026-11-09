#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Merge deep-certificate runs with the output-equivalence classes of the mutants.
usage: deep_report.py BASE_TAG [SURV_TAG ...]   -> formal/pc_deep/report_<BASE>[_<SURV>...].json (overlays applied in order) + markdown table on stdout
Classes: formal/equiv_mut/results.json (miter BMC 60 / k-ind 20) overridden by formal/equiv_mut_retry/retry.json (BMC 30).
UNKNOWN that the retry bounded become EQUIV-BOUNDED. A kill of an EQUIV-* mutant means a proved fact detects an
internal-state change (pc/delay/registers) that has no effect on the pins within the bound: reported separately."""
import json, sys
from pathlib import Path
R = Path(__file__).resolve().parents[1]
cls = {(x['program'], x['mutant']): x['cls'] for x in json.load(open(R / 'formal/equiv_mut/results.json'))['results']}
for x in json.load(open(R / 'formal/equiv_mut_retry/retry.json'))['results']: cls[(x['program'], x['mutant'])] = x['cls']
base = sys.argv[1]; survs = sys.argv[2:]; surv = '_'.join(survs) or None
progs = ['uart_tx', 'uart_rx', 'spi_mode0', 'chk_uart', 'chk_i2c', 'chk_spi_mode0', 'i2c_master']
rows, out = [], dict(base=base, surv=surv, programs={})
T = {}
for p in progs:
    f = R / 'formal/pc_deep' / base / f'{p}.json'
    if not f.exists(): continue
    M = {m['id']: m for m in json.load(open(f))['mutants']}
    for sv in survs:
        if (R / 'formal/pc_deep' / sv / f'{p}.json').exists():
            for m in json.load(open(R / 'formal/pc_deep' / sv / f'{p}.json'))['mutants']: M[m['id']] = m
    by = {}
    for mid, m in M.items():
        c = cls.get((p, mid), 'KILLED-AT-DEPTH-12 (not in equiv study)')
        k = 'killed_llm_unique' if m['llm_unique'] else ('killed' if m['killed'] else 'survived')
        by.setdefault(c, {}).setdefault(k, []).append(mid)
    out['programs'][p] = by
    for c, d in by.items():
        for k, v in d.items(): T.setdefault(c, {}).setdefault(k, 0); T[c][k] += len(v)
out['totals'] = T
nm = f'report_{base}' + (f'_{surv}' if surv else '') + '.json'
(R / 'formal/pc_deep' / nm).write_text(json.dumps(out, indent=1))
print('| class | killed (non-LLM fact) | killed, LLM-unique | survived |\n|---|---|---|---|')
for c in sorted(T):
    d = T[c]; print(f"| {c} | {d.get('killed', 0)} | {d.get('killed_llm_unique', 0)} | {d.get('survived', 0)} |")
