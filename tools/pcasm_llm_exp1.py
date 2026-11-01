#!/usr/bin/env python3
"""Experiment 1: per-mutant survivor feedback for the local LLM proposer.
For each mutant that survives scripted ∪ LLM v2 ∪ targeted (see docs/MUTANT_GAPS.md),
jump mutants first, the model gets ONE concrete bug description (e.g. "pc 11 jumps to 19
instead of 18, skipping `<line 18>`") and is asked for <=4 invariants that hold on the real
program but break under that bug. Proposals are proved on the real program (pcprove harness)
and each PROVED one is checked against that mutant. Local only (llama.cpp on 127.0.0.1).
Output: formal/pc_llm/exp1/<prog>/report.json and formal/pc_llm/exp1/summary.json.
Usage: pcasm_llm_exp1.py [--per-prog 6] [--kinds jmp+1,oe_pin+1,dly+1,const+1,code] [progs...]"""
import sys, json, time, re
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import pcprove, pcasm_llm_v2 as v2
v1 = v2.v1; R = v2.R
PROGS = "uart_tx uart_rx chk_uart i2c_master chk_i2c spi_mode0 chk_spi_mode0".split()
ASK = '''{signals}
{isa}
Program {name} ({n} instructions; pc 0..{last}); listing as "pc: [delay] instruction":
{listing}

A BUG (mutant) changes one instruction: {bug}
Propose up to 4 invariants (Verilog boolean expressions over the signals above) that are TRUE in every reachable
state of the REAL program, but would become FALSE with this bug. Good shapes: "!(c_pc==P) || <fact>", where <fact>
is a pin/oe/register/delay value that is only guaranteed because the original instruction executed; or
"c_pc != P" for a pc the real program can never reach in that context. Be specific to this bug.
Answer with ONLY a JSON array [{{"id": "...", "expr": "..."}}, ...].'''

def survivors():
    out = {}
    for p in PROGS:
        k = set()
        c = json.load(open(R / 'formal/pc' / p / 'certificate.json'))
        allm = {m['id']: m for m in c['mutants']}
        k |= {m['id'] for m in c['mutants'] if m['killed']}
        for t in ('v2_7b', 'v2_7b_tgt'):
            f = R / 'formal/pc_llm' / t / p / 'report.json'
            if f.exists(): k |= {m['id'] for m in json.load(open(f)).get('mutants', []) if m['killed']}
        out[p] = [allm[i] for i in allm if i not in k]
    return out

def describe(mid, desc, pc, w2, rows):
    i2 = pcprove.decode([w2])[0]
    s = f'{mid} ({desc}): original "{rows[pc].strip()}"'
    if mid.endswith('jmp+1'):
        t = i2['arg'] & 63
        s += f'; with the bug it jumps to pc {t} instead of pc {t-1}'
        if t - 1 < len(rows): s += f', skipping "{rows[t-1].strip()}"'
    return s

def main():
    a = sys.argv[1:]
    def opt(k, d):
        if k in a: i = a.index(k); v = a[i + 1]; del a[i:i + 2]; return v
        return d
    per = int(opt('--per-prog', '6')); kinds = opt('--kinds', 'jmp+1,oe_pin+1,dly+1,const+1,code').split(',')
    progs = [x for x in a if not x.startswith('--')] or PROGS
    fs = json.load(open(R / 'tools/llm/fewshot.json'))
    srv = v1.start_server(Path(v1.LLM / 'qwen2.5-coder-7b-instruct-q4_k_m.gguf'), 8089, 8)
    gram = v2.grammar(4); surv = survivors(); summ = {}
    try:
        for name in progs:
            outd = R / 'formal/pc_llm/exp1' / name; outd.mkdir(parents=True, exist_ok=True)
            if (outd / 'report.json').exists():
                summ[name] = json.load(open(outd / 'report.json'))['summary']; print(name, 'done, skipped'); continue
            src = (R / 'firmware' / f'{name}.pe').read_text(); words = v2.assemble(src)
            lst = v2.listing2(src, words); rows = lst.splitlines()
            muts = {mid: (pc, w2, d) for mid, pc, w2, d in pcprove.mutants(src)}
            tgt = sorted(surv[name], key=lambda m: next((i for i, k in enumerate(kinds) if m['id'].endswith(k)), 99))
            tgt = [m for m in tgt if any(m['id'].endswith(k) for k in kinds)][:per]
            recs = []; t0 = time.time()
            for j, m in enumerate(tgt):
                pc, w2, d = muts[m['id']]
                bug = describe(m['id'], d, pc, w2, rows)
                prompt = ASK.format(signals=v1.SIGNALS, isa=v2.ISA, name=name, n=len(words), last=len(words) - 1, listing=lst, bug=bug)
                text, dt, u = v2.ask(8089, prompt, 0.2, 777 + j, gram, maxtok=500)
                props, inv, seen = [], [], set()
                v2.take(text, f'M{j}_', props, inv, seen, 4, 0, 0)
                res = v2.classify(name, src, words, props) if props else []
                acc = [r for r in res if r['status'] == 'PROVED']
                killed, by = False, []
                if acc:
                    pcprove.REF[:] = [str(R / 'formal/pc' / (name + '_llmv2') / 'prog_inv.vh')]
                    pcprove.build_hex(words, R / 'formal/pc' / (name + '_llmv2'))
                    mw = list(words); mw[pc] = w2 & 0xFFFF
                    try:
                        rr = pcprove.prove_all(name, src, mw, [dict(id=r['id'], expr=r['expr']) for r in acc], pcprove.DEPTH, tag='_llmexp1mut')
                        by = [r['id'] for r in rr if r['status'] in ('REFUTED', 'INV-FAIL')]
                    except AssertionError:
                        by = ['fwinv:HALT/abstraction']
                    pcprove.REF.clear(); killed = bool(by)
                recs.append(dict(mutant=m['id'], bug=bug, gen_secs=round(dt, 1), text=text, results=res, killed=killed, by=by))
                print(name, m['id'], f'{dt:.0f}s props={len(props)} proved={len(acc)}', 'KILLED' if killed else 'survived', flush=True)
            sm = dict(targeted=len(tgt), killed=sum(r['killed'] for r in recs),
                      proposed=sum(len(r['results']) for r in recs),
                      proved=sum(sum(x['status'] == 'PROVED' for x in r['results']) for r in recs),
                      secs=round(time.time() - t0, 1), new_kills=[r['mutant'] for r in recs if r['killed']])
            (outd / 'report.json').write_text(json.dumps(dict(program=name, summary=sm, records=recs), indent=1))
            summ[name] = sm; print(name, sm, flush=True)
        tot = dict(targeted=sum(s['targeted'] for s in summ.values()), killed=sum(s['killed'] for s in summ.values()),
                   new_kills={p: s['new_kills'] for p, s in summ.items() if s['new_kills']}, per_program=summ,
                   baseline_hybrid_kills='32/137')
        tot['hybrid_after'] = f"{32 + tot['killed']}/137"
        (R / 'formal/pc_llm/exp1/summary.json').write_text(json.dumps(tot, indent=1)); print('SUMMARY', tot, flush=True)
    finally:
        if srv: srv.terminate()

if __name__ == '__main__':
    main()
