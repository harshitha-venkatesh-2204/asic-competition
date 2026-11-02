#!/usr/bin/env python3
"""Combined certificate: scripted (formal/pc) + trace-guided (exp3, formal/pc_trace)
+ LLM (exp1 formal/pc_llm/exp1, exp5 formal/pc_trace_llm) properties, deduplicated by
expression, RE-PROVED together on the golden program, then every program mutant
(pcprove.mutants) re-checked against ALL accepted facts at one uniform BMC depth.

usage: combined_cert.py [PROG...] [--depth K]   (resumable: skips programs with a certificate)
out:   formal/pc_combined/<prog>/certificate.json, formal/pc_combined/summary.json
Kill rule as pcprove: an accepted fact is REFUTED / INV-FAIL on the mutant, or fwinv HALT."""
import json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import pcprove

R = Path(__file__).resolve().parents[1]
OUT = R / 'formal' / 'pc_combined'
SRCS = [('scripted', 'formal/pc/{p}/certificate.json'), ('trace', 'formal/pc_trace/{p}/report.json'),
        ('llm_exp1', 'formal/pc_llm/exp1/{p}/report.json'), ('llm_trace', 'formal/pc_trace_llm/{p}/report.json')]


def walk(x):
    if isinstance(x, dict):
        if 'expr' in x and x.get('status') == 'PROVED': yield x
        for v in x.values(): yield from walk(v)
    elif isinstance(x, list):
        for v in x: yield from walk(v)


def gather(p):
    seen, props, origin = set(), [], {}
    for tag, pat in SRCS:
        f = R / pat.format(p=p)
        if not f.exists(): continue
        for x in walk(json.load(open(f))):
            e = ' '.join(x['expr'].split())
            if e in seen: continue
            seen.add(e); pid = f'{tag}_{len(props)}'
            props.append(dict(id=pid, expr=e, src=tag)); origin[pid] = tag
    return props


def main():
    a = sys.argv[1:]; depth = pcprove.DEPTH
    if '--depth' in a: i = a.index('--depth'); depth = int(a[i + 1]); del a[i:i + 2]
    progs = a or sorted(d.name for d in (R / 'formal/pc').iterdir() if (d / 'certificate.json').exists() and '_' not in d.name.replace('chk_', '').replace('spi_mode0', 'x').replace('uart_', 'x').replace('i2c_master', 'x'))
    summ = {}
    for p in progs:
        od = OUT / p; cf = od / 'certificate.json'
        if cf.exists():
            summ[p] = json.load(open(cf))['summary']; print(p, 'done, skipped', flush=True); continue
        od.mkdir(parents=True, exist_ok=True); t0 = time.time()
        src = (R / 'firmware' / f'{p}.pe').read_text(); words = pcprove.assemble(src)
        props = gather(p)
        res = pcprove.prove_all(p, src, words, props, depth, tag='_trcomb')
        acc = [r for r in res if r['status'] == 'PROVED']
        print(p, f'{len(acc)}/{len(res)} re-proved', flush=True)
        pcprove.REF[:] = [str(R / 'formal/pc' / (p + '_trcomb') / 'prog_inv.vh')]
        mres = []
        for mid, pc, w2, desc in pcprove.mutants(src):
            mw = list(words); mw[pc] = w2 & 0xFFFF
            try:
                rr = pcprove.prove_all(p, src, mw, [dict(r) for r in acc], depth, tag='_trcombmut')
                by = [r['id'] for r in rr if r['status'] in ('REFUTED', 'INV-FAIL')]
            except AssertionError:
                by = ['fwinv:HALT/abstraction']
            srcs = sorted({b.rsplit('_', 1)[0] for b in by})
            mres.append(dict(id=mid, desc=desc, killed=bool(by), by=by, by_source=srcs))
            print('  ', mid, 'KILLED' if by else 'survived', srcs, flush=True)
        pcprove.REF.clear()
        cnt = {t: sum(r['src'] == t for r in acc) for t, _ in SRCS}
        sm = dict(props=len(res), accepted=len(acc), accepted_by_source=cnt, mutants=len(mres),
                  killed=sum(m['killed'] for m in mres), depth=depth, secs=round(time.time() - t0, 1))
        cf.write_text(json.dumps(dict(program=p, proposer='combined: scripted + trace (exp3) + LLM (exp1, exp5)',
                                      summary=sm, results=res, mutants=mres), indent=1))
        summ[p] = sm; print(p, sm, flush=True)
    tot = dict(mutants=sum(s['mutants'] for s in summ.values()), killed=sum(s['killed'] for s in summ.values()), per_program=summ)
    (OUT / 'summary.json').write_text(json.dumps(tot, indent=1)); print('SUMMARY', tot, flush=True)


if __name__ == '__main__':
    main()
