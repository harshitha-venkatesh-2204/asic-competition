#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Deep combined certificate (2026-11-04).

Same facts and same kill rule as tools/combined_cert.py (a fact PROVED unbounded by k-induction on the
golden program is violated by a concrete BMC counterexample on the mutant), with three changes:
  1. one BMC per mutant with ALL facts asserted together (each still a named assert `P_<id>`), instead
     of one BMC + one k-induction per fact. The k-induction step on the mutant never decided a kill.
  2. the pe_core internal assertions are removed in the mutant harness (`chformal -assert -remove`), so
     only certificate facts can kill; any failing non-fact assertion is reported, never counted.
  3. a deeper uniform depth (default 80, set with --depth). Divergence times in the equivalence miters
     (formal/equiv_mut) go up to ~78 cycles, so depth 12 could not reach most bugs.
New fact sources (each must be PROVED on the golden program with k-induction before use):
  cfg       : control-flow-edge fact from the program's CFG (template, deterministic, no LLM)
  llm_surv  : survivor-guided LLM facts, formal/pc_deep/<prog>/llm_surv.json (tools/llm_surv.py)
Attribution: ALL facts; if killed, NON-LLM facts; if killed, SCRIPTED-only; plus OLD pool (the 4 sources of
combined_cert.py) to separate the depth effect from new facts. LLM-unique kill = ALL kills, NON-LLM does not.
usage: deep_cert.py [PROG...] [--depth K] [--jobs J] [--tag T]   (resumable per program)
out:   formal/pc_deep/<tag>/<prog>.json, formal/pc_deep/<tag>/summary.json"""
import json, os, re, subprocess, sys, time, shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import pcprove

R = pcprove.R
AUX = '''  // aux monitor registers (deep_cert): previous pc and whether the previous cycle was out of reset
  reg [5:0] f_ppc = 0; reg [3:0] f_pdly = 0; reg f_pv = 0;
  always @(posedge clk) begin f_ppc <= c_pc; f_pdly <= c_dly; f_pv <= rst_n; end
'''
# golden-proof harness = pcprove harness + aux registers (old facts do not use them)
pcprove.HARNESS = pcprove.HARNESS.replace('`include "fw_common.vh"\n', '`include "fw_common.vh"\n' + AUX)
OLD = ('scripted', 'trace', 'llm_exp1', 'llm_trace')
LLM = ('llm_exp1', 'llm_trace', 'llm_surv')
MUTH = '''`default_nettype none
`define FW_FREE_VIOL
module pc_h (input wire clk, rst_n, run, soft_rst, input wire [15:0] clkdiv,
  input wire tx_we, input wire [7:0] tx_wdata, input wire rx_re, input wire [7:0] pins_in,
  input wire viol_clr, input wire [15:0] seed);
`include "fw_common.vh"
''' + AUX + '''  always @(*) assume (run && clkdiv == 0);
`include "ref_inv.vh"
  always @(*) if (rst_n) begin
{asserts}
  end
endmodule
'''
MSBY = '''[options]
mode bmc
depth {depth}
[engines]
smtbmc yices
[script]
read_verilog -formal -DFW_HEX="prog.hex" pe_fifo.v pe_core.v
read_verilog -formal -sv h.sv
prep -top pc_h
chformal -assert -remove pe_core
memory_map
opt -fast
[files]
{src}/pe_fifo.v
{src}/pe_core.v
{root}/formal/fw_common.vh
h.sv
ref_inv.vh
prog.hex
'''


def cfg_fact(words):
    """Control-flow edges of the golden program: every pc change is a CFG edge (pc+1, a jump target,
    or 0 by soft reset); pc may stay unchanged only while a delay counts down or at an instruction that
    can stall (wait, halt, pull, push, within) or jumps to itself."""
    E, S = set(), set()
    for pc in range(64):
        w = words[pc] if pc < len(words) else 0xE000
        op, a = w >> 13, w & 511
        if op == 1 or op == 7 or (op == 5 and a >> 6 in (0, 1)) or (op == 6 and a >> 7 == 2):
            S.add(pc)                       # may stall: wait / halt / pull / push / within
        if op == 7: continue
        if op == 0:
            E.add((pc, a & 63))
            if a >> 6: E.add((pc, (pc + 1) & 63))
        else: E.add((pc, (pc + 1) & 63))
    E = sorted(e for e in E if e[0] < len(words))
    body = ' || '.join(f'(f_ppc == {a} && c_pc == {b})' for a, b in E)
    st = ' || '.join(f'f_ppc == {a}' for a in sorted(S) if a < len(words)) or "1'b0"
    return dict(id='cfg_edges', src='cfg', expr=f'!f_pv || c_pc == 0 || (c_pc == f_ppc && (f_pdly != 0 || {st})) || {body}')


def bmc(d, words, facts, depth, ref):
    d.mkdir(parents=True, exist_ok=True)
    (d / 'prog.hex').write_text('\n'.join(f'{w:04x}' for w in words + [0xE000] * (64 - len(words))) + '\n')
    (d / 'ref_inv.vh').write_text(Path(ref).read_text().replace('wire f_inv', 'wire f_ref'))
    (d / 'h.sv').write_text(MUTH.format(asserts='\n'.join(f'    P_{f["id"]}: assert ({f["expr"]});' for f in facts)))
    (d / 'm.sby').write_text(MSBY.format(depth=depth, root=R, src=os.environ.get('PC_SRC', str(R / 'src'))))
    t = time.time()
    r = subprocess.run([pcprove.SBY, '-f', 'm.sby'], cwd=d, capture_output=True, text=True, timeout=7200)
    out = r.stdout
    if 'DONE (PASS' in out: st = 'PASS'
    elif 'DONE (FAIL' in out: st = 'FAIL'
    else: st = 'ERROR'
    failed = sorted(set(re.findall(r'P_([A-Za-z0-9_+\-]+)', ' '.join(l for l in out.splitlines() if 'ssert' in l and 'fail' in l.lower()))))
    steps = re.findall(r'Checking assertions in step (\d+)', out)
    shutil.rmtree(d / 'm', ignore_errors=True)
    return dict(st=st, failed=failed, step=int(steps[-1]) if steps else None, secs=round(time.time() - t, 1),
                tail='' if st != 'ERROR' else out[-400:])


def prove_new(p, facts, name):
    """PROVE new facts on the golden program (pcprove harness + aux regs, BMC 12 then k-induction k=4)."""
    src = (R / 'firmware' / f'{p}.pe').read_text(); words = pcprove.assemble(src)
    res = pcprove.prove_all(p, src, words, facts, 12, tag='_deepnew_' + name)
    d = R / 'formal/pc_deep/new'; d.mkdir(parents=True, exist_ok=True)
    (d / f'{p}_{name}.json').write_text(json.dumps(res, indent=1))
    return res


def facts_for(p):
    c = json.load(open(R / 'formal/pc_combined' / p / 'certificate.json'))
    F = [dict(id=r['id'].replace('+', 'p'), src=r['src'], expr=r['expr']) for r in c['results'] if r['status'] == 'PROVED']
    for f in sorted((R / 'formal/pc_deep/new').glob(f'{p}_*.json')):   # new proved facts (cfg, llm_surv)
        F += [x for x in json.load(open(f)) if x.get('status') == 'PROVED']
    return F


def kill(r):
    return r['st'] == 'FAIL' and bool(r['failed'])


def main():
    a = sys.argv[1:]; depth, jobs, tag, only = 80, 6, 'd80', None
    for k in ('--depth', '--jobs', '--tag', '--only-surv'):
        if k in a:
            i = a.index(k); v = a[i + 1]; del a[i:i + 2]
            if k == '--depth': depth = int(v)
            elif k == '--jobs': jobs = int(v)
            elif k == '--only-surv': only = v   # re-check only mutants that survived run <only> (e.g. after new facts)
            else: tag = v
    if '--prove-cfg' in a:
        a.remove('--prove-cfg')
        for p in a:
            w = pcprove.assemble((R / 'firmware' / f'{p}.pe').read_text())
            print(p, [(r['id'], r['status'], r['secs']) for r in prove_new(p, [cfg_fact(w)], 'cfg')], flush=True)
        return
    progs = a or ['uart_tx', 'uart_rx', 'spi_mode0', 'chk_uart', 'chk_i2c', 'chk_spi_mode0', 'i2c_master']
    OUT = R / 'formal/pc_deep' / tag; OUT.mkdir(parents=True, exist_ok=True)
    for p in progs:
        of = OUT / f'{p}.json'
        if of.exists(): print(p, 'done, skipped', flush=True); continue
        t0 = time.time(); src = (R / 'firmware' / f'{p}.pe').read_text(); words = pcprove.assemble(src)
        F = facts_for(p); ref = R / 'formal/pc' / (p + '_trcomb') / 'prog_inv.vh'
        assert ref.exists(), ref
        sets = {'all': F, 'nonllm': [f for f in F if f['src'] not in LLM], 'scripted': [f for f in F if f['src'] == 'scripted'],
                'old': [f for f in F if f['src'] in OLD]}
        print(p, 'facts', {k: len(v) for k, v in sets.items()}, flush=True)

        gold = bmc(R / 'formal/pc_deep/work' / tag / p / '_golden', list(words), sets['all'], depth, ref)
        print('  ', p, 'GOLDEN control (must PASS):', gold['st'], gold['failed'], gold['secs'], 's', flush=True)
        assert gold['st'] == 'PASS', gold

        def one(m):
            mid, pc, w2, desc = m; mw = list(words); mw[pc] = w2 & 0xFFFF
            base = R / 'formal/pc_deep/work' / tag / p / mid.replace('+', 'p')
            rec = dict(id=mid, desc=desc)
            rec['all'] = bmc(base / 'all', mw, sets['all'], depth, ref)
            if kill(rec['all']):
                for s in ('nonllm', 'scripted', 'old'):
                    ids = {f['id'] for f in sets[s]}
                    if ids & set(rec['all']['failed']):   # same counterexample already violates a fact in s
                        rec[s] = dict(st='FAIL', failed=sorted(ids & set(rec['all']['failed'])), step=rec['all']['step'], via='same-trace')
                    else:
                        rec[s] = bmc(base / s, mw, sets[s], depth, ref) if sets[s] else dict(st='EMPTY', failed=[])
            rec['killed'] = kill(rec['all'])
            rec['llm_unique'] = rec['killed'] and not kill(rec.get('nonllm', {'st': 'x'}))
            print('  ', p, mid, 'KILLED' if rec['killed'] else rec['all']['st'], 'step', rec['all']['step'],
                  'llm_unique' if rec['llm_unique'] else '', rec['all']['failed'][:4], rec['all']['secs'], 's', flush=True)
            return rec
        with ThreadPoolExecutor(jobs) as ex:
            ML = pcprove.mutants(src)
            if only:
                prev = json.load(open(R / 'formal/pc_deep' / only / f'{p}.json'))['mutants']
                sv = {m['id'] for m in prev if not m['killed']}; ML = [m for m in ML if m[0] in sv]
            M = list(ex.map(one, ML))
        k = lambda s: sum(kill(m[s]) for m in M if s in m)
        sm = dict(program=p, depth=depth, golden_control=gold['st'], facts={s: len(v) for s, v in sets.items()}, mutants=len(M),
                  killed=k('all'), killed_nonllm=k('nonllm'), killed_scripted=k('scripted'), killed_old=k('old'),
                  llm_unique=sum(m['llm_unique'] for m in M), errors=sum(m['all']['st'] == 'ERROR' for m in M),
                  secs=round(time.time() - t0, 1))
        of.write_text(json.dumps(dict(summary=sm, mutants=M), indent=1)); print(p, sm, flush=True)
    S = [json.load(open(f))['summary'] for f in sorted(OUT.glob('*.json')) if f.name != 'summary.json']
    tot = {k: sum(s[k] for s in S) for k in ('mutants', 'killed', 'killed_nonllm', 'killed_scripted', 'killed_old', 'llm_unique', 'errors')}
    (OUT / 'summary.json').write_text(json.dumps(dict(depth=depth, total=tot, per_program=S), indent=1)); print('SUMMARY', tot, flush=True)


if __name__ == '__main__':
    main()
