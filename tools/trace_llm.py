#!/usr/bin/env python3
"""exp5: local-LLM properties with counterexample-trace context, for DISTINGUISHABLE survivors that the
scripted trace facts (tools/trace_props.py, formal/pc_trace/) did not kill. The model sees the program
listing, the bug, and the miter trace window before divergence (golden vs mutant pc/oe/pins/viol per
cycle) and proposes <=4 invariants. Proposals are proved on the real program; PROVED ones are re-checked on
the mutant at depth 12 and, if they survive, at max(12, T+4) (same kill rule as trace_props).
Local only (llama.cpp 127.0.0.1:8089). Output: formal/pc_trace_llm/<prog>/report.json + summary.json.
Resumable per program. usage: trace_llm.py [--win 8] [progs...]"""
import sys, json, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import pcprove, pcasm_llm_v2 as v2, pcasm_llm_exp1 as e1, trace_props as tp
v1 = v2.v1; R = pcprove.R; OUT = R / 'formal/pc_trace_llm'
ASK = e1.ASK.replace('Propose up to 4', 'A simulation of REAL vs BUGGY from reset, same inputs (last cycles before outputs diverge at cycle {T}):\n{trace}\n'
                     'viol_valid/viol_code/viol_pc are also signals.\nPropose up to 4')

def table(rows, T, win):
    h = 'cyc | real pc oe pins viol code | bug pc oe pins viol code'
    L = [h] + [f'{t} | {r.get("apc")} {r.get("ae")} {(r.get("ao") or 0) & (r.get("ae") or 0)} {r.get("av")} {r.get("ac")}'
               f' | {r.get("bpc")} {r.get("be")} {(r.get("bo") or 0) & (r.get("be") or 0)} {r.get("bv")} {r.get("bc")}'
               for t, r in enumerate(rows) if T - win <= t <= T]
    return '\n'.join(L)

def main():
    a = sys.argv[1:]; win = 8
    if '--win' in a: i = a.index('--win'); win = int(a[i + 1]); del a[i:i + 2]
    tgt = {}
    for f in sorted((R / 'formal/pc_trace').glob('*/report.json')):
        rep = json.load(open(f)); tgt[rep['program']] = [r['mutant'] for r in rep['records'] if not r['kill12'] and not r['kill_deep']]
    srv = v1.start_server(Path(v1.LLM / 'qwen2.5-coder-7b-instruct-q4_k_m.gguf'), 8089, 8)
    gram = v2.grammar(4); summ = {}
    try:
        for name in (a or sorted(tgt)):
            od = OUT / name; od.mkdir(parents=True, exist_ok=True)
            if (od / 'report.json').exists():
                summ[name] = json.load(open(od / 'report.json'))['summary']; print(name, 'done, skipped', flush=True); continue
            src = (R / 'firmware' / f'{name}.pe').read_text(); words = v2.assemble(src)
            lst = v2.listing2(src, words); rows_l = lst.splitlines()
            muts = {mid: (pc, w2, d) for mid, pc, w2, d in pcprove.mutants(src)}
            recs, t0 = [], time.time()
            for j, m in enumerate(tgt[name]):
                pc, w2, d = muts[m]
                tr = tp.vcd(tp.EQ / name / m / 'm_bmc/engine_0/trace.vcd'); T, _ = tp.candidates(tr, 6)
                prompt = ASK.format(signals=v1.SIGNALS, isa=v2.ISA, name=name, n=len(words), last=len(words) - 1, listing=lst,
                                    bug=e1.describe(m, d, pc, w2, rows_l), T=T, trace=table(tr, T, win))
                text, dt, _ = v2.ask(8089, prompt, 0.2, 991 + j, gram, maxtok=500)
                props, inv, seen = [], [], set(); v2.take(text, f'L{j}_', props, inv, seen, 4, 0, 0)
                res = v2.classify(name, src, words, props) if props else []
                acc = [dict(id=r['id'], expr=r['expr']) for r in res if r['status'] == 'PROVED']
                k12, kdeep = [], []
                if acc:
                    pcprove.REF[:] = [str(R / 'formal/pc' / (name + '_llmv2') / 'prog_inv.vh')]
                    pcprove.build_hex(words, R / 'formal/pc' / (name + '_llmv2'))
                    mw = list(words); mw[pc] = w2 & 0xFFFF
                    for dep, out in ((pcprove.DEPTH, k12), (max(pcprove.DEPTH, T + 4), kdeep)):
                        try:
                            rr = pcprove.prove_all(name, src, mw, acc, dep, tag='_trllmmut')
                            out += [r['id'] for r in rr if r['status'] in ('REFUTED', 'INV-FAIL')]
                        except AssertionError:
                            out.append('fwinv:HALT/abstraction')
                        if out and dep == pcprove.DEPTH: kdeep[:] = out; break
                    pcprove.REF.clear()
                recs.append(dict(mutant=m, T=T, gen_secs=round(dt, 1), text=text, results=res, kill12=k12, kill_deep=kdeep))
                print(name, m, f'T={T} props={len(props)} proved={len(acc)}', 'K12' if k12 else ('KDEEP' if kdeep else 'survived'), flush=True)
            sm = dict(targeted=len(recs), proposed=sum(len(r['results']) for r in recs),
                      proved=sum(sum(x['status'] == 'PROVED' for x in r['results']) for r in recs),
                      killed12=sum(bool(r['kill12']) for r in recs), killed_deep=sum(bool(r['kill_deep']) for r in recs),
                      secs=round(time.time() - t0, 1))
            (od / 'report.json').write_text(json.dumps(dict(program=name, summary=sm, records=recs), indent=1))
            summ[name] = sm; print(name, sm, flush=True)
        tot = {k: sum(s[k] for s in summ.values()) for k in ('targeted', 'proposed', 'proved', 'killed12', 'killed_deep')}
        tot['per_program'] = summ; (OUT / 'summary.json').write_text(json.dumps(tot, indent=1)); print('SUMMARY', tot, flush=True)
    finally:
        if srv: srv.terminate()

if __name__ == '__main__':
    main()
