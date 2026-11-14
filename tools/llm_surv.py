#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Survivor-guided LLM proposer (2026-11-04, post-set templates 2026-11-06), local only
(llama.cpp on 127.0.0.1:8089, qwen2.5-coder-7b q4).

Targets ONLY mutants that survive the deep certificate (formal/pc_deep/<tag>/<prog>.json, all non-LLM and
old LLM facts at depth 80). For each survivor the model sees:
  * the program listing and ISA sheet, the bug (mutated instruction),
  * the golden-vs-mutant miter trace before the outputs diverge (formal/equiv_mut/.../trace.vcd) if there is one,
  * the already-proved facts that mention the mutated pc (novelty: "do not repeat these"),
  * two one-cycle-history signals added to the harness, f_ppc (pc of the previous cycle) and f_pdly (c_dly of the
    previous cycle), and templates for entry/cycle-budget facts that use them,
  * (2026-11-06) few-shot post-`set` / entry-constant pattern with held-out style examples and the program's
    own set x/y sites listed as candidate seeds (tools/postset_mine.hint_block).
Novelty filter: proposals equal (whitespace-normalised) to any pooled fact or earlier proposal are dropped.
Gate: every proposal is proved on the golden program (BMC 12 + k-induction k=4, pcprove harness + aux registers);
only PROVED facts are kept (formal/pc_deep/new/<prog>_<src>.json). The kill check is done
by tools/deep_cert.py (a later run over the same survivors with all facts), not here; here we only do a quick
per-mutant BMC (depth 80) with the mutant's own new facts, for the report.
usage: llm_surv.py [--tag d80] [--samples 2] [--force] [--src llm_surv|llm_postset] [--eqdir equiv_mut_v2] [--only-cls DISTINGUISHABLE] PROG...
out: formal/pc_deep/llm_surv/<prog>[_<src>].json  and  formal/pc_deep/new/<prog>_<src>.json"""
import json, sys, time, re
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import deep_cert as dc, pcprove
import pcasm_llm_propose as v1
v1.IDENT |= {'f_ppc', 'f_pdly'}; v1.WIDTH.update(f_ppc=6, f_pdly=4)
import pcasm_llm_v2 as v2, pcasm_llm_exp1 as e1, trace_props as tp, trace_llm as tl
import postset_mine as psm
v2.SIGS = sorted(v1.IDENT, key=len, reverse=True)
R = pcprove.R
CLS = {(x['program'], x['mutant']): x['cls'] for x in json.load(open(R / 'formal/equiv_mut/results.json'))['results']}
CLS.update({(x['program'], x['mutant']): x['cls'] for x in json.load(open(R / 'formal/equiv_mut_retry/retry.json'))['results']})

SIGX = v1.SIGNALS.replace('No $functions, no past values', 'No $functions, no other past values') + '''
One-cycle history (the ONLY past values available):
  f_ppc[5:0]     c_pc in the previous cycle  (so "c_pc == K && f_ppc != K" means "pc K was just entered")
  f_pdly[3:0]    c_dly in the previous cycle'''

ASK = '''{signals}

{isa}

Program {name}.pe ({n} instructions, c_pc is 0..{last}). Listing (pc: [delay] instruction):
{listing}

A BUG (mutant) changes one instruction: {bug}
These properties are ALREADY proved and do NOT detect this bug (do not repeat them or trivial variants):
{known}
{trace}
{postset_hint}
Propose up to 4 NEW invariants that are TRUE in every reachable state of the REAL program but FALSE with this bug.
Think about what is different right after the mutated instruction executes. Useful shapes with the history signals:
  "!(c_pc == K && f_ppc == J) || c_x == V"     value of X when pc K is entered from pc J (AFTER `set x V` at J)
  "!(c_pc == K && f_ppc == J) || c_y == V"     value of Y when pc K is entered from pc J (AFTER `set y V` at J)
  "!(c_pc == K && f_ppc != K) || c_dly == D"   delay loaded on entry to pc K is exactly D (cycle budget)
  "!(c_pc == K && f_ppc == J) || c_out[P] == V" pin level on that transition
  "!(viol_valid && viol_pc == P) || viol_code == C"   the code raised at checking pc P
  "!(c_pc == K) || c_y <= V", "!(f_ppc == J && c_pc != J) || c_pc == T"   where control goes after pc J
PRIORITY when the bug is a mutated `set x/y` constant (const+1): propose the matching post-set entry fact first
(see the candidate list above). That shape kills the constant-off-by-one class.
Answer with ONLY a JSON array [{{"id": "...", "expr": "..."}}, ...].'''


CN = {0: 'always', 1: '!x', 2: 'x--', 3: '!y', 4: 'y--', 5: 'lb', 6: 'txe', 7: '!txe'}


def v2bug(mid, w, w2):
    """2026-11-10: plain-language effect of a held-out v2 mutant (PE_MUTSET=v2), so the model sees the bug."""
    a, b = w & 511, w2 & 511
    k = mid.split('_', 1)[1]
    if k == 'condsw': return f'; with the bug the jump condition is {CN[(b >> 6) & 7]} instead of {CN[(a >> 6) & 7]} (same target pc {a & 63})'
    if k == 'jmp-1': return f'; with the bug it jumps to pc {b & 63} instead of pc {a & 63}'
    if k == 'const-1': return f'; with the bug the register is loaded with {b & 127} instead of {a & 127}'
    if k == 'xysw': return f'; with the bug the constant {a & 127} goes to register {"y" if b >> 7 == 3 else "x"} instead of {"y" if a >> 7 == 3 else "x"}'
    if k == 'lvlflip': return f'; with the bug the pin is driven to {(b >> 3) & 1} instead of {(a >> 3) & 1}'
    if k == 'wpolflip': return f'; with the bug it waits for level {(b >> 8) & 1} instead of {(a >> 8) & 1}'
    if k == 'wpin+1': return f'; with the bug it waits on pin {b & 7} instead of pin {a & 7}'
    if k == 'dly-1': return f'; with the bug the delay is {(w2 >> 9) & 15} instead of {(w >> 9) & 15} cycles'
    if k == 'elvlflip': return f'; with the bug it checks for level {(b >> 6) & 1} instead of {(a >> 6) & 1}'
    return ''


def main():
    a = sys.argv[1:]; tag, samples, force, src_tag = 'd80', 2, False, 'llm_surv'
    if '--tag' in a: i = a.index('--tag'); tag = a[i + 1]; del a[i:i + 2]
    if '--samples' in a: i = a.index('--samples'); samples = int(a[i + 1]); del a[i:i + 2]
    if '--src' in a: i = a.index('--src'); src_tag = a[i + 1]; del a[i:i + 2]
    if '--force' in a: a.remove('--force'); force = True
    # 2026-11-13: v2 survivors: read classes + golden-vs-mutant miter counterexamples from a v2 equiv dir
    # (formal/equiv_mut_v2), and optionally target only one class (e.g. DISTINGUISHABLE).
    eqdir, only_cls = 'equiv_mut', None
    if '--eqdir' in a: i = a.index('--eqdir'); eqdir = a[i + 1]; del a[i:i + 2]
    if '--only-cls' in a: i = a.index('--only-cls'); only_cls = a[i + 1]; del a[i:i + 2]
    if eqdir != 'equiv_mut':
        for f in sorted((R / 'formal' / eqdir).glob('results_*.json')):
            CLS.update({(x['program'], x['mutant']): x['cls'] for x in json.load(open(f))['results']})
    OUT = R / 'formal/pc_deep/llm_surv'; OUT.mkdir(parents=True, exist_ok=True)
    gram = v2.grammar(4)
    srv = v1.start_server(Path(v1.LLM / 'qwen2.5-coder-7b-instruct-q4_k_m.gguf'), 8089, 6)
    try:
        for name in a:
            of = OUT / (f'{name}_{src_tag}.json' if src_tag != 'llm_surv' else f'{name}.json')
            if of.exists() and not force: print(name, 'done, skipped', flush=True); continue
            dj = json.load(open(R / 'formal/pc_deep' / tag / f'{name}.json'))
            surv = [m['id'] for m in dj['mutants'] if not m['killed']]
            # output-equivalent (EQUIV-PROVED) survivors are skipped: no pin-level bug to find; real bugs first
            if only_cls: surv = [m for m in surv if CLS.get((name, m)) == only_cls]
            surv = sorted([m for m in surv if CLS.get((name, m)) != 'EQUIV-PROVED'],
                          key=lambda m: ['DISTINGUISHABLE', 'EQUIV-BOUNDED'].index(CLS[(name, m)]) if CLS.get((name, m)) in ('DISTINGUISHABLE', 'EQUIV-BOUNDED') else 2)
            src = (R / 'firmware' / f'{name}.pe').read_text(); words = pcprove.assemble(src)
            lst = v2.listing2(src, words); rows = lst.splitlines()
            muts = {mid: (pc, w2, d) for mid, pc, w2, d in pcprove.mutants(src)}
            # Novelty pool excludes hand/postset so the LLM can rediscover those shapes under src=llm_postset
            # (deterministic postset kills are measured separately and must not inflate llm_unique).
            pool = dc.facts_for(name)
            seen = {v1.norm(f['expr']) for f in pool if f.get('src') not in ('hand', 'postset')}
            hint = psm.hint_block(words)
            ref = R / 'formal/pc' / (name + '_trcomb') / 'prog_inv.vh'
            recs, keep, t0 = [], [], time.time()
            for j, mid in enumerate(surv):
                pc, w2, d = muts[mid]
                known = [f['expr'] for f in pool if f.get('src') not in ('hand', 'postset') and re.search(rf'\b{pc}\b', f['expr'])][:12] or ['(none)']
                vf = R / 'formal' / eqdir / name / mid / 'm_bmc/engine_0/trace.vcd'
                trace = ''
                if vf.exists():
                    tr = tp.vcd(vf); T, _ = tp.candidates(tr, 6)
                    trace = f'A simulation of REAL vs BUGGY from reset with the same inputs (outputs first differ at cycle {T}):\n{tl.table(tr, T, 10)}\n'
                bug = e1.describe(mid, d, pc, w2, rows) + v2bug(mid, words[pc], w2)
                prompt = ASK.format(signals=SIGX, isa=v2.ISA, name=name, n=len(words), last=len(words) - 1, listing=lst,
                                    bug=bug, known='\n'.join('  ' + k for k in known),
                                    trace=trace, postset_hint=hint)
                props, inv, gen = [], [], 0.0
                for s in range(samples):
                    text, dt, _ = v2.ask(8089, prompt, 0.2 if s == 0 else 0.7, 4242 + 31 * j + s, gram, maxtok=500); gen += dt
                    v2.take(text, f'S{j}_{s}_', props, inv, seen, 4 * samples, s, 0)
                for p in props: p['id'] = re.sub(r'\W', '_', f'ls_{mid}_{p["id"]}')[:60]
                res = pcprove.prove_all(name, src, words, props, 12, tag='_llmsurv') if props else []
                acc = [dict(id=r['id'], expr=r['expr'], src=src_tag, status='PROVED', target=mid) for r in res if r['status'] == 'PROVED']
                k = None
                if acc:
                    mw = list(words); mw[pc] = w2 & 0xFFFF
                    k = dc.bmc(R / 'formal/pc_deep/work/llm_surv' / name / mid.replace('+', 'p'), mw, acc, 80, ref)
                keep += acc
                recs.append(dict(mutant=mid, gen_secs=round(gen, 1), proposed=len(props), invalid=len(inv),
                                 status={r['id']: r['status'] for r in res}, exprs={r['id']: r['expr'] for r in res},
                                 own_kill=bool(k and dc.kill(k)), own_kill_by=(k or {}).get('failed', []), own_step=(k or {}).get('step')))
                print(name, mid, f'proposed={len(props)} invalid={len(inv)} proved={len(acc)}',
                      'OWN-KILL' if recs[-1]['own_kill'] else 'no-kill', recs[-1]['own_kill_by'][:3], flush=True)
            (R / 'formal/pc_deep/new' / f'{name}_{src_tag}.json').write_text(json.dumps(keep, indent=1))
            sm = dict(targeted=len(recs), proposed=sum(r['proposed'] for r in recs), invalid=sum(r['invalid'] for r in recs),
                      proved=len(keep), own_kills=sum(r['own_kill'] for r in recs), secs=round(time.time() - t0, 1), src=src_tag)
            of.write_text(json.dumps(dict(program=name, summary=sm, records=recs), indent=1)); print(name, sm, flush=True)
    finally:
        if srv: srv.terminate()


if __name__ == '__main__':
    main()
