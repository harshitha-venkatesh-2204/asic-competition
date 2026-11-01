#!/usr/bin/env python3
"""Trace-guided property generation for DISTINGUISHABLE surviving mutants (deterministic, no LLM).
For each mutant classified DISTINGUISHABLE by tools/mutant_equiv.py, read its miter counterexample
(formal/equiv_mut/<prog>/<mut>/m_bmc/engine_0/trace.vcd), find the first cycle T where the golden (A)
and mutant (B) observable outputs differ, and emit pc-conditioned output facts (oe, driven pins, viol_valid/viol_code) taken from the GOLDEN
core over a window before T, at both A's and B's pc:  !(c_pc==P) || c_oe==V  /  (c_out&c_oe)==V.
Plus static latched-violation facts !(viol_valid && viol_pc==P) || viol_code==C per checking
instruction. Candidates are proved on the real program (pcprove harness, depth 12, k=4); PROVED ones are re-checked
on the mutant. A kill = BMC counterexample on the mutant at depth 12 (same as the certificate check), and,
reported separately, at depth max(12, T+4) ("deep" kill). Both are sound (a concrete trace).
Output: formal/pc_trace/<prog>/report.json, formal/pc_trace/summary.json. Resumable per program.
usage: trace_props.py [--win 6] [progs...]"""
import sys, json, time, collections
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import pcprove
R = pcprove.R; EQ = R / 'formal/equiv_mut'; OUT = R / 'formal/pc_trace'
SIG = ('apc', 'ao', 'ae', 'av', 'ac', 'bpc', 'bo', 'be', 'bv', 'bc')

def vcd(path):
    ids, scope, cur, rows, t = {}, [], {}, [], None
    for line in open(path):
        w = line.split()
        if not w: continue
        if w[0] == '$scope': scope.append(w[2])
        elif w[0] == '$upscope': scope.pop()
        elif w[0] == '$var' and scope == ['miter'] and w[4] in SIG: ids[w[3]] = w[4]
        elif w[0][0] == '#':
            if t is not None: rows.append(dict(cur))
            t = int(w[0][1:])
        elif w[0][0] == 'b' and w[1] in ids:
            b = w[0][1:]; cur[ids[w[1]]] = int(b, 2) if set(b) <= set('01') else None
        elif w[0][0] in '01' and w[0][1:] in ids: cur[ids[w[0][1:]]] = int(w[0][0])
    rows.append(dict(cur)); return rows

def candidates(rows, win):
    T = next((i for i, r in enumerate(rows) if None not in (r.get('ao'), r.get('ae'), r.get('bo'), r.get('be'))
              and ((r['ao'] & r['ae']) != (r['bo'] & r['be']) or r['ae'] != r['be'] or r.get('av') != r.get('bv') or (r.get('av') and r.get('ac') != r.get('bc')))), len(rows) - 1)
    C = {}
    for r in rows[max(0, T - win):T + 1]:
        if r.get('apc') is None: continue
        for P in {r['apc'], r.get('bpc')} - {None}:
            C[f'tr_pc{P}_oe{r["ae"]}'] = f'!(c_pc == {P}) || c_oe == 8\'d{r["ae"]}'
            if r.get('av') is not None:
                C[f'tr_pc{P}_v{r["av"]}'] = f'!(c_pc == {P}) || viol_valid == {r["av"]}'
                if r['av']: C[f'tr_pc{P}_vc{r["ac"]}'] = f'!(c_pc == {P}) || !viol_valid || viol_code == {r["ac"]}'
            C[f'tr_pc{P}_po{r["ao"] & r["ae"]}'] = f'!(c_pc == {P}) || (c_out & c_oe) == 8\'d{r["ao"] & r["ae"]}'
    return T, [dict(id=k, expr=v) for k, v in C.items()]

def main():
    a = sys.argv[1:]; win = 6
    if '--win' in a: i = a.index('--win'); win = int(a[i + 1]); del a[i:i + 2]
    res = json.load(open(EQ / 'results.json'))['results']
    D = collections.defaultdict(list)
    for r in res:
        if r['cls'] == 'DISTINGUISHABLE': D[r['program']].append(r['mutant'])
    summ = {}
    for name in (a or sorted(D)):
        od = OUT / name; od.mkdir(parents=True, exist_ok=True)
        if (od / 'report.json').exists():
            summ[name] = json.load(open(od / 'report.json'))['summary']; print(name, 'done, skipped', flush=True); continue
        src = (R / 'firmware' / f'{name}.pe').read_text(); words = pcprove.assemble(src)
        muts = {mid: (pc, w2) for mid, pc, w2, _ in pcprove.mutants(src)}
        per, allc, t0 = {}, {}, time.time()
        # static companion facts: a latched violation's code matches the checking instruction at viol_pc
        lat = {}
        for i in pcprove.decode(words):
            if i['op'] == 6 and i['arg'] >> 7 in (1, 2) and (i['arg'] >> 3) & 7: lat[i['pc']] = (i['arg'] >> 3) & 7
            if i['op'] == 6 and i['arg'] >> 7 == 3 and not (i['arg'] >> 6) & 1: lat[i['pc']] = i['arg'] & 63
        stat = [dict(id=f'tr_vpc{P}_code{C}', expr=f'!(viol_valid && viol_pc == {P}) || viol_code == {C}') for P, C in lat.items()]
        for m in D[name]:
            T, c = candidates(vcd(EQ / name / m / 'm_bmc/engine_0/trace.vcd'), win)
            c += stat; per[m] = dict(T=T, cands=[x['id'] for x in c]); allc.update({x['id']: x for x in c})
        gold = pcprove.prove_all(name, src, words, list(allc.values()), pcprove.DEPTH, tag='_trgold')
        st = {g['id']: g['status'] for g in gold}
        print(name, len(allc), 'candidates', sum(s == 'PROVED' for s in st.values()), 'proved', flush=True)
        recs = []
        for m in D[name]:
            acc = [allc[i] for i in per[m]['cands'] if st[i] == 'PROVED']
            k12, kdeep = [], []
            if acc:
                pcprove.REF[:] = [str(R / 'formal/pc' / (name + '_trgold') / 'prog_inv.vh')]
                pc, w2 = muts[m]; mw = list(words); mw[pc] = w2 & 0xFFFF
                for dep, lst in ((pcprove.DEPTH, k12), (max(pcprove.DEPTH, per[m]['T'] + 4), kdeep)):
                    try:
                        rr = pcprove.prove_all(name, src, mw, acc, dep, tag='_trmut')
                        lst += [r['id'] for r in rr if r['status'] in ('REFUTED', 'INV-FAIL')]
                    except AssertionError:
                        lst.append('fwinv:HALT/abstraction')
                    if lst and dep == pcprove.DEPTH: kdeep[:] = lst; break
                pcprove.REF.clear()
            recs.append(dict(mutant=m, T=per[m]['T'], proposed=len(per[m]['cands']), proved=len(acc), kill12=k12, kill_deep=kdeep))
            print(name, m, f'T={per[m]["T"]} prop={len(per[m]["cands"])} proved={len(acc)}', 'K12' if k12 else ('KDEEP' if kdeep else 'survived'), flush=True)
        sm = dict(distinguishable=len(D[name]), candidates=len(allc), proved=sum(s == 'PROVED' for s in st.values()),
                  killed12=sum(bool(r['kill12']) for r in recs), killed_deep=sum(bool(r['kill_deep']) for r in recs),
                  secs=round(time.time() - t0, 1))
        (od / 'report.json').write_text(json.dumps(dict(program=name, summary=sm, golden=gold, records=recs), indent=1))
        summ[name] = sm; print(name, sm, flush=True)
    tot = {k: sum(s[k] for s in summ.values()) for k in ('distinguishable', 'candidates', 'proved', 'killed12', 'killed_deep')}
    tot['per_program'] = summ
    (OUT / 'summary.json').write_text(json.dumps(tot, indent=1)); print('SUMMARY', tot, flush=True)

if __name__ == '__main__':
    main()
