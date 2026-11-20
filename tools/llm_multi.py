#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Multi-instruction / frame LLM proposer (2026-11-18), local only (llama.cpp on 127.0.0.1:8089, qwen2.5-coder-7b q4).

Why: the rule-based isa facts (tools/isa_mine.py) state what each instruction WRITES when it executes, so they
catch every v2 mutant at its first execution whenever the written value / next pc differs. They say nothing
about what an instruction must NOT change (frame conditions), nor about values carried across several
instructions (e.g. "x at `read` equals the command minus 4", "y is still 1 when the ACK branch is taken").
Those are the only places left where an LLM fact can kill a v2 mutant that scripted + isa facts miss.

Same gate and kill rule as tools/llm_surv.py. Differences:
  * targets = v2 survivors from formal/pc_deep/v2_final.json (killed by nothing, not EQUIV-PROVED), so every
    target is by construction missed by ALL scripted + isa facts at depth 80;
  * the model also sees the one-cycle operand history used by isa (f_px, f_py, f_pin, f_plb) and is asked
    for multi-instruction / frame / ordering invariants, with the isa facts at that pc listed as "known";
  * src = llm_multi (counted as LLM in tools/deep_cert.py; never NON-LLM).
usage: PE_MUTSET=v2 llm_multi.py [--samples 3] [--force] PROG...
out: formal/pc_deep/llm_surv/<prog>_llm_multi.json and formal/pc_deep/new/<prog>_llm_multi.json"""
import json, sys, time, re
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import llm_surv as ls
import deep_cert as dc, pcprove
import pcasm_llm_propose as v1
v1.IDENT |= {'f_px', 'f_py', 'f_pin', 'f_plb'}; v1.WIDTH.update(f_px=8, f_py=8, f_pin=8)
import pcasm_llm_v2 as v2, pcasm_llm_exp1 as e1
v2.SIGS = sorted(v1.IDENT, key=len, reverse=True)
R = pcprove.R
SIGX = ls.SIGX + '''
  f_px[7:0], f_py[7:0]  c_x / c_y in the previous cycle
  f_pin[7:0]            pins_in in the previous cycle
  f_plb                 c_lb in the previous cycle'''

ASK = '''{signals}

{isa}

Program {name}.pe ({n} instructions, c_pc is 0..{last}). Listing (pc: [delay] instruction):
{listing}

A BUG (mutant) changes one instruction: {bug}
Per-instruction facts like these are ALREADY proved for every pc and do NOT detect this bug (do not repeat them):
{known}

They only say what an instruction WRITES. Propose up to 4 NEW invariants that are TRUE in every reachable state of the
REAL program but FALSE with this bug, of the kinds per-instruction facts cannot express:
  * frame conditions: a register / pin / lb that an instruction does NOT write keeps its value, e.g.
      "!(c_pc == K && f_ppc == J) || c_x == f_px"      (pc J does not change x)
  * values carried across several instructions: what a register must hold when a LATER pc is entered, e.g.
      "!(c_pc == K && f_ppc != K) || c_y <= 1"   or   "!(c_pc == K) || c_lb == 1" (lb still set by an earlier wait)
  * relations between registers along a path, loop-count bounds, protocol ordering (which pc may follow which).
Think about which state the bug leaves DIFFERENT (also registers it fails to write, or writes by mistake) and at
which later pc the real program relies on that state. Answer with ONLY a JSON array [{{"id": "...", "expr": "..."}}, ...].'''


def main():
    a = sys.argv[1:]; samples, force, src_tag = 3, False, 'llm_multi'
    if '--samples' in a: i = a.index('--samples'); samples = int(a[i + 1]); del a[i:i + 2]
    if '--force' in a: a.remove('--force'); force = True
    fin = json.load(open(R / 'formal/pc_deep/v2_final.json'))['mutants']
    OUT = R / 'formal/pc_deep/llm_surv'; OUT.mkdir(parents=True, exist_ok=True)
    gram = v2.grammar(4)
    srv = v1.start_server(Path(v1.LLM / 'qwen2.5-coder-7b-instruct-q4_k_m.gguf'), 8089, 4)
    try:
        for name in a:
            of = OUT / f'{name}_{src_tag}.json'
            if of.exists() and not force: print(name, 'done, skipped', flush=True); continue
            surv = sorted(k.split('/', 1)[1] for k, v in fin.items() if k.startswith(name + '/')
                          and not v.startswith('KILLED') and 'EQUIV-PROVED' not in v)
            src = (R / 'firmware' / f'{name}.pe').read_text(); words = pcprove.assemble(src)
            lst = v2.listing2(src, words); rows = lst.splitlines()
            muts = {mid: (pc, w2, d) for mid, pc, w2, d in pcprove.mutants(src)}
            pool = dc.facts_for(name)
            seen = {v1.norm(f['expr']) for f in pool}
            ref = R / 'formal/pc' / (name + '_trcomb') / 'prog_inv.vh'
            recs, keep, t0 = [], [], time.time()
            for j, mid in enumerate(surv):
                pc, w2, d = muts[mid]
                # 2026-11-18 fix: show known facts with plain decimal literals. The grammar has no sized literals, and with
                # "6'd38" in the prompt the model wrote "f_ppc == 638" (never true -> vacuously PROVED, can never kill).
                known = [re.sub(r"\d+'[db](\d+)", r"\1", f['expr']) for f in pool if f.get('src') == 'isa' and f['id'].startswith(f'isa_pc{pc}_')][:8] or ['(none)']
                bug = e1.describe(mid, d, pc, w2, rows) + ls.v2bug(mid, words[pc], w2)
                prompt = ASK.format(signals=SIGX, isa=v2.ISA, name=name, n=len(words), last=len(words) - 1, listing=lst,
                                    bug=bug, known='\n'.join('  ' + k for k in known))
                props, inv, gen = [], [], 0.0
                for s in range(samples):
                    text, dt, _ = v2.ask(8089, prompt, 0.2 if s == 0 else 0.7, 5151 + 37 * j + s, gram, maxtok=600); gen += dt
                    v2.take(text, f'M{j}_{s}_', props, inv, seen, 4 * samples, s, 0)
                # literals wider than every compared signal (all <= 8 bits except viol_ts/fz_cnt) are vacuous: drop
                big = [p for p in props if any(int(n) > 255 for n in re.findall(r'\b\d+\b', p['expr']))]
                inv += [dict(sample=-1, round=0, error='vacuous literal > 255: ' + p['expr']) for p in big]
                props = [p for p in props if p not in big]
                for p in props: p['id'] = re.sub(r'\W', '_', f'lm_{mid}_{p["id"]}')[:60]
                res = pcprove.prove_all(name, src, words, props, 12, tag='_llmmulti') if props else []
                acc = [dict(id=r['id'], expr=r['expr'], src=src_tag, status='PROVED', target=mid) for r in res if r['status'] == 'PROVED']
                k = None
                if acc:
                    mw = list(words); mw[pc] = w2 & 0xFFFF
                    k = dc.bmc(R / 'formal/pc_deep/work/llm_multi' / name / mid.replace('+', 'p'), mw, acc, 80, ref)
                keep += acc
                recs.append(dict(mutant=mid, gen_secs=round(gen, 1), proposed=len(props), invalid=len(inv),
                                 status={r['id']: r['status'] for r in res}, exprs={r['id']: r['expr'] for r in res},
                                 own_kill=bool(k and dc.kill(k)), own_kill_by=(k or {}).get('failed', []), own_step=(k or {}).get('step')))
                print(name, mid, f'proposed={len(props)} invalid={len(inv)} proved={len(acc)}',
                      'OWN-KILL' if recs[-1]['own_kill'] else 'no-kill', recs[-1]['own_kill_by'][:3], recs[-1]['own_step'], flush=True)
            (R / 'formal/pc_deep/new' / f'{name}_{src_tag}.json').write_text(json.dumps(keep, indent=1))
            sm = dict(targeted=len(recs), proposed=sum(r['proposed'] for r in recs), invalid=sum(r['invalid'] for r in recs),
                      proved=len(keep), own_kills=sum(r['own_kill'] for r in recs), secs=round(time.time() - t0, 1), src=src_tag)
            of.write_text(json.dumps(dict(program=name, summary=sm, records=recs), indent=1)); print(name, sm, flush=True)
    finally:
        if srv: srv.terminate()


if __name__ == '__main__':
    main()
