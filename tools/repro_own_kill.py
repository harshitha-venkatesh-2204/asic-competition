#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Reproduce one LLM own-kill under strict attribution (2026-11-19).
1. re-prove the LLM fact on the GOLDEN program (pcprove.prove_all, k=12) -> must be PROVED (non-vacuity: also checks the pc
   it references exists in the program);
2. BMC the mutant at depth 80 with ONLY that fact (deep_cert.bmc) -> kill?;
3. look up the NON-LLM (scripted + isa) result for the same mutant in the strict deep_cert run -> if NON-LLM also kills,
   the kill is NOT strict LLM-unique.
usage: PE_MUTSET=v2 repro_own_kill.py PROG MUTANT FACT_ID [NONLLM_TAG]"""
import json, os, re, sys
from pathlib import Path
os.environ.setdefault('PE_MUTSET', 'v2')
sys.path.insert(0, str(Path(__file__).resolve().parent))
import deep_cert as dc, pcprove
R = pcprove.R
prog, mid, fid = sys.argv[1:4]; tag = sys.argv[4] if len(sys.argv) > 4 else 'v2d80i'
rec = next(r for r in json.load(open(R / f'formal/pc_deep/llm_surv/{prog}_llm_multi.json'))['records'] if r['mutant'] == mid)
expr = rec['exprs'][fid]
src = (R / 'firmware' / f'{prog}.pe').read_text(); words = pcprove.assemble(src)
pcs = [int(x) for x in re.findall(r'(?:c_pc|f_ppc)\s*==\s*(\d+)', expr)]
out = dict(program=prog, mutant=mid, fact=fid, expr=expr, n_instr=len(words), referenced_pcs=pcs,
           pcs_in_range=all(0 <= p < len(words) for p in pcs))
res = pcprove.prove_all(prog, src, words, [dict(id=fid, expr=expr)], 12, tag='_repro')
out['golden'] = res[0]['status'] if res else 'NONE'
muts = {m: (pc, w2) for m, pc, w2, _ in pcprove.mutants(src)}
pc, w2 = muts[mid]; mw = list(words); mw[pc] = w2 & 0xFFFF
ref = R / 'formal/pc' / (prog + '_trcomb') / 'prog_inv.vh'
k = dc.bmc(R / 'formal/pc_deep/repro_nov19' / prog / mid.replace('+', 'p'), mw,
           [dict(id=fid, expr=expr, src='llm_multi', status='PROVED')], 80, ref)
out['llm_only_bmc80'] = dict(st=k.get('st'), failed=k.get('failed'), step=k.get('step'), killed=bool(dc.kill(k)))
nl = {m['id']: m for m in json.load(open(R / f'formal/pc_deep/{tag}/{prog}.json'))['mutants']}.get(mid)
out['nonllm_' + tag] = nl and dict(nonllm=nl['nonllm'], scripted=nl['scripted'].get('st'), killed=nl['killed'], llm_unique=nl['llm_unique'])
out['strict_llm_unique'] = bool(out['golden'] == 'PROVED' and out['pcs_in_range'] and out['llm_only_bmc80']['killed']
                                and not (nl and nl['nonllm']['st'] == 'FAIL'))
print(json.dumps(out, indent=1))
(R / 'formal/pc_deep/repro_nov19' / f'{prog}_{mid}.json').write_text(json.dumps(out, indent=1))
