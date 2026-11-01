#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Before/after table for the local-LLM proposer: scripted baseline, v1, and v2 ablations computed from one v2 run
(every property records its sample/round, every mutant records which properties kill it).
usage: llm_v2_compare.py V2TAG [TARGETED_TAG]  -> markdown on stdout"""
import json, sys
from pathlib import Path
R = Path(__file__).resolve().parent.parent
P = ['uart_tx', 'uart_rx', 'chk_uart', 'i2c_master', 'chk_i2c', 'spi_mode0', 'chk_spi_mode0']
V1 = 'qwen2.5-coder-7b-instruct-q4_k_m'
ABS = 'fwinv:HALT/abstraction'
ld = lambda f: json.load(open(f)) if Path(f).exists() else None
base = {p: ld(R / 'formal/pc' / p / 'certificate.json') for p in P}
NM = sum(len(base[p]['mutants']) for p in P)

def kills(muts, ids):
    """mutant ids killed by any accepted property in ids (abstraction kills count when ids is non-empty)"""
    return {m['id'] for m in muts or [] if m['killed'] and ids and (set(m['by']) & ids or ABS in m['by'])}

def row(name, stats, ks, gen):
    k = sum(len(v) for v in ks.values())
    return f"| {name} | {stats[0]} | {stats[1]} | {stats[2]} | {stats[3]} | {stats[4]} | {stats[5]} | {k}/{NM} = {100*k/NM:.0f}% | {gen} |"

out = ['| proposer | proposed | valid | PROVED | refuted | bounded | vacuous+taut | mutants killed | LLM gen time |', '|---|---|---|---|---|---|---|---|---|']
bk = {p: kills(base[p]['mutants'], set(base[p]['accepted'])) for p in P}
br = [r for p in P for r in base[p]['results']]
st = lambda rs: [len(rs), len(rs), sum(r['status'] == 'PROVED' for r in rs), sum(r['status'] == 'REFUTED' for r in rs), sum(r['status'] == 'BOUNDED' for r in rs), 'n/a']
out.append(row('scripted (rule-based) - baseline', st(br), bk, '0 s'))
bnf = {p: kills(base[p]['mutants'], set(base[p]['accepted']) - {'cert_state_space'}) for p in P}
out.append(row('scripted without `f_ref` (the whole-state-space certificate the LLM cannot name)', ['-'] * 6, bnf, '0 s'))
v1 = {p: ld(R / 'formal/pc_llm' / V1 / p / 'report.json') for p in P}
v1k = {p: kills(v1[p].get('mutants'), {r['id'] for r in v1[p]['results'] if r['status'] == 'PROVED'}) for p in P}
out.append(row('LLM v1 7B (before)', [sum(v1[p][k] for p in P) for k in ('proposed', 'valid', 'proved', 'refuted', 'bounded')] +
               [sum(v1[p]['vacuous'] + v1[p]['tautology'] for p in P)], v1k, f"{sum(v1[p]['gen_secs'] for p in P):.0f} s"))

def v2rows(tag, label, union_with=None):
    reps = {p: ld(R / 'formal/pc_llm' / tag / p / 'report.json') for p in P}
    if not all(reps.values()): out.append(f'| {label}: incomplete ({sum(bool(v) for v in reps.values())}/7 programs) |'); return {}
    subsets = [('sample 0 only (grammar + few-shot, T=0.2)', lambda r: r.get('sample') == 0 and r.get('round', 0) == 0),
               ('all samples, no repair', lambda r: r.get('round', 0) == 0),
               ('all samples + cex repair (full v2)', lambda r: True)]
    last = {}
    for nm, f in subsets:
        rs = {p: [r for r in reps[p]['results'] if f(r)] for p in P}
        allr = [r for p in P for r in rs[p]]
        inv = [i for p in P for i in reps[p]['invalid'] if f(i) and i.get('error') not in ('duplicate', 'over cap')]
        valid = len(allr); prop = valid + len(inv) + sum(1 for p in P for i in reps[p]['invalid'] if f(i) and i.get('error') in ('duplicate', 'over cap'))
        ks = {p: kills(reps[p].get('mutants'), {r['id'] for r in rs[p] if r['status'] == 'PROVED'}) for p in P}
        c = lambda s: sum(r['status'] == s for r in allr)
        out.append(row(f'{label}: {nm}', [prop, valid, c('PROVED'), c('REFUTED'), c('BOUNDED'), c('VACUOUS') + c('TAUTOLOGY')], ks,
                       f"{sum(reps[p]['gen_secs'] for p in P):.0f} s (whole run)" if nm.startswith('all samples +') else ''))
        last = ks
    return last

v2k = v2rows(sys.argv[1], 'LLM v2 7B')
if v2k:
    out.append(row('**hybrid: scripted ∪ LLM v2**', ['-'] * 6, {p: bk[p] | v2k[p] for p in P}, ''))
tk = {}
if len(sys.argv) > 2:
    tk = v2rows(sys.argv[2], 'LLM v2 targeted (sees scripted cert + survivors)')
    if tk:
        out.append(row('**hybrid: scripted ∪ LLM v2 ∪ targeted**', ['-'] * 6, {p: bk[p] | v2k.get(p, set()) | tk[p] for p in P}, ''))
print('\n'.join(out))
print('\nPer program: mutants killed (scripted | v1 | v2 | targeted | hybrid) and mutants killed by the LLM that scripted misses')
print('| program | mutants | scripted | v1 | v2 | targeted | hybrid | new kills (not in scripted) |\n|---|---|---|---|---|---|---|---|')
for p in P:
    h = bk[p] | v2k.get(p, set()) | tk.get(p, set())
    print(f"| {p} | {len(base[p]['mutants'])} | {len(bk[p])} | {len(v1k[p])} | {len(v2k.get(p, ()))} | {len(tk.get(p, ())) if tk else '-'} | {len(h)} | {', '.join(sorted(h - bk[p])) or '-'} |")
