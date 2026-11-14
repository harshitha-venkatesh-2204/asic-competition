#!/usr/bin/env python3
"""Merge held-out v2 mutant results per mutant (v2d40 + v2d80l recheck) and the survivor equivalence classes.

- killed  = killed at depth 40 (v2d40) OR killed at depth 80 in the strict recheck of v2d40 survivors (v2d80l).
- llm_unique (strict) = the kill needs an LLM fact: the conjunction of ALL non-LLM facts (scripted/old/mined/hand)
  does not kill it at that depth (as recorded per mutant by deep_cert.py).
- survivor classes from tools/mutant_equiv_v2.py (miter BMC 40 / k-ind 20). The first run used the narrow
  observable set (pins/oe/viol/halted); uart_rx was re-run with the wider miter (adds FIFO status/data + flag)
  in formal/equiv_mut_v2w/_controls/uart_rx and that overrides the narrow result for uart_rx.
Only EQUIV-PROVED would ever leave the denominator; EQUIV-BOUNDED/UNKNOWN/DISTINGUISHABLE stay survivors.
Writes formal/pc_deep/v2_merged.json and prints a markdown table."""
import json, collections
from pathlib import Path
R = Path(__file__).resolve().parent.parent
PROGS = ['uart_tx', 'uart_rx', 'spi_mode0', 'chk_uart', 'chk_i2c', 'chk_spi_mode0', 'i2c_master']
def load(tag, p): return {m['id']: m for m in json.load(open(R / 'formal/pc_deep' / tag / f'{p}.json'))['mutants']}
eq = {}
for f in sorted((R / 'formal/equiv_mut_v2').glob('results_*.json')):
    for r in json.load(open(f))['results']: eq[(r['program'], r['mutant'])] = r['cls']
wide = {}
W = R / 'formal/equiv_mut_v2w/_controls/uart_rx'; WJ = R / 'formal/equiv_mut_v2w/results_uart_rx_wide.json'
if W.exists():   # scratch dirs (gitignored) -> small committed json
    for d in sorted(W.iterdir()):
        b = (d / 'm_bmc/status'); pr = (d / 'm_prove/status')
        if not b.exists(): continue
        bs = b.read_text().split()[0]
        if bs == 'FAIL': c = 'DISTINGUISHABLE'
        elif bs == 'PASS': c = 'EQUIV-PROVED' if pr.exists() and pr.read_text().split()[0] == 'PASS' else 'EQUIV-BOUNDED'
        else: c = 'UNKNOWN'
        wide[d.name] = c
    WJ.write_text(json.dumps({'miter': 'wide (pins/oe/viol/halted + FIFO status/data + flag)', 'bmc_depth': 40, 'kind': 20,
                              'note': 'pc3_condsw is the control (KILLED at depth 80)', 'results': wide}, indent=1))
elif WJ.exists(): wide = json.load(open(WJ))['results']
rows, tot = [], collections.Counter()
detail = {}
for p in PROGS:
    a, b = load('v2d40', p), load('v2d80l', p)
    assert set(b) == {m for m, x in a.items() if not x['killed']}, p
    c = collections.Counter(); c['mutants'] = len(a)
    for mid, m in a.items():
        if m['killed']:
            c['k40'] += 1; c['llm_unique'] += m['llm_unique']; st = 'KILLED@40' + (' LLM-UNIQUE' if m['llm_unique'] else '')
        else:
            n = b[mid]
            if n['killed']:
                c['k80'] += 1; c['llm_unique'] += n['llm_unique']; st = 'KILLED@80' + (' LLM-UNIQUE' if n['llm_unique'] else '')
            else:
                if p == 'uart_rx' and mid in wide: cls = wide[mid]; note = ' (wide miter)'
                else: cls = eq.get((p, mid), 'NOT-RUN'); note = ''
                c['surv'] += 1; c[cls] += 1; st = 'SURVIVOR ' + cls + note
        detail[f'{p}/{mid}'] = st
    c['killed'] = c['k40'] + c['k80']
    tot.update(c); rows.append((p, c))
keys = ['mutants', 'k40', 'k80', 'killed', 'llm_unique', 'surv', 'EQUIV-PROVED', 'EQUIV-BOUNDED', 'UNKNOWN', 'DISTINGUISHABLE', 'NOT-RUN']
print('| program | ' + ' | '.join(keys) + ' |'); print('|' + '---|' * (len(keys) + 1))
for p, c in rows + [('**total**', tot)]: print(f'| {p} | ' + ' | '.join(str(c[k]) for k in keys) + ' |')
json.dump({'per_program': {p: dict(c) for p, c in rows}, 'total': dict(tot), 'mutants': detail},
          open(R / 'formal/pc_deep/v2_merged.json', 'w'), indent=1)
