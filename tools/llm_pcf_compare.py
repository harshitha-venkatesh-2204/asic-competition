#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Side-by-side table: scripted proposer (formal/pc/<p>/certificate.json) vs local-LLM runs (formal/pc_llm/<tag>/<p>/report.json).
usage: llm_pcf_compare.py TAG [TAG...]   -> markdown on stdout"""
import json, sys
from pathlib import Path
R = Path(__file__).resolve().parent.parent
P = ['uart_tx', 'uart_rx', 'chk_uart', 'i2c_master', 'chk_i2c', 'spi_mode0', 'chk_spi_mode0']
base = {p: json.load(open(R / 'formal/pc' / p / 'certificate.json')) for p in P}
kb = lambda c: {m['id'] for m in c.get('mutants', []) if m['killed']}
print('| proposer | proposed | valid (syntax) | PROVED (accepted) | refuted (cex) | bounded (induction inconclusive) | vacuous | tautology | error/timeout | mutants killed | LLM gen time |')
print('|---|---|---|---|---|---|---|---|---|---|---|')
tot = [0] * 3
for p in P:
    c = base[p]; res = c['results']
    tot[0] += len(res); tot[1] += len(c['accepted']); tot[2] += len(kb(c))
nm = sum(len(base[p].get('mutants', [])) for p in P)
br = [r for p in P for r in base[p]['results']]
print(f"| scripted (rule-based) | {tot[0]} | {tot[0]} | {tot[1]} | {sum(r['status']=='REFUTED' for r in br)} | "
      f"{sum(r['status']=='BOUNDED' for r in br)} | n/a | n/a | {sum(r['status'] in ('ERROR','INV-FAIL') for r in br)} | {tot[2]}/{nm} = {100*tot[2]/nm:.0f}% | 0 s |")
for tag in sys.argv[1:]:
    reps = {p: json.load(open(R / 'formal/pc_llm' / tag / p / 'report.json')) for p in P
            if (R / 'formal/pc_llm' / tag / p / 'report.json').exists()}
    s = lambda k: sum(r[k] for r in reps.values())
    kl = sum(sum(m['killed'] for m in r.get('mutants', [])) for r in reps.values())
    ml = sum(len(r.get('mutants', [])) or len(base[p].get('mutants', [])) for p, r in reps.items())
    un = sum(len(kb(base[p]) | {m['id'] for m in r.get('mutants', []) if m['killed']}) for p, r in reps.items())
    nov = sum(len({m['id'] for m in r.get('mutants', []) if m['killed']} - kb(base[p])) for p, r in reps.items())
    print(f"| LLM {tag} ({len(reps)} progs) | {s('proposed')} | {s('valid')} | {s('proved')} | {s('refuted')} | {s('bounded')} | "
          f"{s('vacuous')} | {s('tautology')} | {s('error')+s('inv_fail')} | {kl}/{ml} = {100*kl/max(ml,1):.0f}% "
          f"(union with scripted {un}/{ml}; {nov} killed only by LLM) | {s('gen_secs'):.0f} s |")
print()
print('Per program (PROVED/proposed, mutants killed):')
print('| program | scripted | ' + ' | '.join(sys.argv[1:]) + ' |')
print('|---|---|' + '---|' * len(sys.argv[1:]))
for p in P:
    row = [f"{len(base[p]['accepted'])}/{len(base[p]['results'])}, {len(kb(base[p]))}/{len(base[p].get('mutants', []))}"]
    for tag in sys.argv[1:]:
        f = R / 'formal/pc_llm' / tag / p / 'report.json'
        if f.exists():
            r = json.load(open(f)); row.append(f"{r['proved']}/{r['proposed']}, {r.get('mutants_killed', '0/0 (none accepted)')}")
        else: row.append('-')
    print(f'| {p} | ' + ' | '.join(row) + ' |')
