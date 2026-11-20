#!/usr/bin/env python3
"""Final merge of the held-out v2 mutant set (2026-11-16).

killed  = killed in ANY strict run on v2: v2d40 (depth 40), v2d80l, v2d80c, v2d80i (depth 80, survivors only).
          v2d80i i2c_master may still be running; its per-mutant checkpoint (*.partial.jsonl) is used and the
          result is labeled PARTIAL until the json exists.
llm_unique (strict, final) = killed, needs an LLM fact, and is NOT killed by the full NON-LLM pool including the
          rule-based `isa` facts. The 16 kills that were LLM-unique before `isa` existed were re-run with --only-ids
          (tag v2reattr); that per-mutant result overrides the earlier attribution.
survivor class: EQUIV-PROVED from the dead-code lockstep miter (formal/equiv_mut_dead/chk_spi_mode0_v2) overrides the
          wide/narrow observable miter class (v2_merged.json). Only EQUIV-PROVED leaves the denominator.
Writes formal/pc_deep/v2_final.json and prints a markdown table."""
import json, collections
from pathlib import Path
R = Path(__file__).resolve().parent.parent; D = R / 'formal/pc_deep'
PROGS = ['uart_tx', 'uart_rx', 'spi_mode0', 'chk_uart', 'chk_i2c', 'chk_spi_mode0', 'i2c_master']
def load(tag, p):
    f = D / tag / f'{p}.json'
    if f.exists(): return {m['id']: m for m in json.load(open(f))['mutants']}, True
    pf = D / tag / f'{p}.partial.jsonl'
    if pf.exists(): return {m['id']: m for m in map(json.loads, open(pf))}, False
    return {}, False
merged = json.load(open(D / 'v2_merged.json'))['mutants']   # per-mutant state after v2d40 + v2d80l + miter classes
reattr = {}
for p in PROGS:
    r, _ = load('v2reattr', p); reattr.update({(p, k): v for k, v in r.items()})
dead = {}
# 2026-11-18: + full-state lockstep miters for condsw survivors decided by an lb invariant (tools/equiv_lbdead.py)
for DR in (R / 'formal/equiv_mut_dead/chk_spi_mode0_v2/results.json', R / 'formal/equiv_mut_dead/v2_lb/results.json'):
    if DR.exists():
        for r in json.load(open(DR))['results']:
            if r.get('cls') == 'EQUIV-PROVED' and r.get('role', 'target') == 'target': dead[(r['program'], r['mutant'])] = 'EQUIV-PROVED'
keys = ['mutants', 'killed', 'llm_unique', 'llm_unique_pre_isa', 'surv', 'EQUIV-PROVED', 'EQUIV-BOUNDED', 'UNKNOWN', 'DISTINGUISHABLE', 'pending']
rows, tot, detail, partial = [], collections.Counter(), {}, []
for p in PROGS:
    c = collections.Counter()
    later = {}
    # v2d120 (2026-11-18): depth-120 recheck of EQUIV-BOUNDED survivors; chk_uart crashed on a 7200 s sby timeout after 3/8
    # v2d92 (2026-11-19): depth-92 recheck of the last 4 chk_uart survivors (timeouts recorded, not fatal)
    for tag in ('v2d80c', 'v2d80i', 'v2d120', 'v2d92'):
        m, done = load(tag, p)
        if p == 'i2c_master' and tag == 'v2d80i' and not done: partial.append(f'{p} v2d80i ({len(m)}/34 rechecked)')
        if tag == 'v2d120' and not done and m: partial.append(f'{p} v2d120 (crashed after {len(m)} rechecked)')
        if tag == 'v2d92' and not done: partial.append(f'{p} v2d92 ({len(m)} rechecked so far)' if m else f'{p} v2d92 (running, 0 done)') if (D / tag).exists() and p == 'chk_uart' else None
        later.update({k: v for k, v in m.items() if v['killed']} | {k: later.get(k, v) for k, v in m.items() if not v['killed']})
    ids = sorted(k.split('/', 1)[1] for k in merged if k.startswith(p + '/'))
    for mid in ids:
        c['mutants'] += 1; st = merged[f'{p}/{mid}']
        if st.startswith('KILLED'):
            c['killed'] += 1
            pre = 'LLM-UNIQUE' in st; c['llm_unique_pre_isa'] += pre
            uniq = pre and not ((p, mid) in reattr and not reattr[(p, mid)]['llm_unique'])
            assert not pre or (p, mid) in reattr, (p, mid)
            c['llm_unique'] += uniq
            detail[f'{p}/{mid}'] = st.split()[0] + (' LLM-UNIQUE' if uniq else (' LLM-UNIQUE-pre-isa (now also NON-LLM isa)' if pre else ''))
        elif mid in later and later[mid]['killed']:
            c['killed'] += 1; detail[f'{p}/{mid}'] = 'KILLED@80 (isa/strict recheck)' + (' LLM-UNIQUE' if later[mid]['llm_unique'] else '')
            c['llm_unique'] += later[mid]['llm_unique']
        else:
            cls = dead.get((p, mid)) or st.replace('SURVIVOR ', '').split(' (')[0]
            if p == 'i2c_master' and mid not in later and partial: c['pending'] += 1; detail[f'{p}/{mid}'] = 'PENDING (v2d80i running) ' + cls
            else: c['surv'] += 1; c[cls] += 1; detail[f'{p}/{mid}'] = 'SURVIVOR ' + cls
    tot.update(c); rows.append((p, c))
print('| program | ' + ' | '.join(keys) + ' |'); print('|' + '---|' * (len(keys) + 1))
for p, c in rows + [('**total**', tot)]: print(f'| {p} | ' + ' | '.join(str(c[k]) for k in keys) + ' |')
denom = tot['mutants'] - tot['EQUIV-PROVED']
print(f"\nkilled {tot['killed']}/{tot['mutants']}; killed or EQUIV-PROVED {tot['killed'] + tot['EQUIV-PROVED']}/{tot['mutants']}; "
      f"kill rate excl. proved-equivalent {tot['killed']}/{denom}; strict LLM-unique {tot['llm_unique']} (pre-isa {tot['llm_unique_pre_isa']})"
      + (f"; PARTIAL: {', '.join(partial)}" if partial else '; COMPLETE'))
json.dump({'partial': partial, 'per_program': {p: dict(c) for p, c in rows}, 'total': dict(tot), 'mutants': detail},
          open(D / 'v2_final.json', 'w'), indent=1)
