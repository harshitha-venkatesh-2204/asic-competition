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
  llm_surv  : survivor-guided LLM facts, formal/pc_deep/new/<prog>_llm_surv.json (tools/llm_surv.py)
  llm_postset: survivor-guided LLM facts steered by post-set templates (tools/llm_surv.py --src llm_postset)
  postset   : deterministic post-set entry facts (tools/postset_mine.py) — NON-LLM, not llm_unique
  hand      : manually written facts — NON-LLM
Attribution: ALL facts; if killed, NON-LLM facts; if killed, SCRIPTED-only; plus OLD pool (the 4 sources of
combined_cert.py) to separate the depth effect from new facts. LLM-unique kill = ALL kills, NON-LLM does not
(NON-LLM = every non-LLM source incl. scripted, trace, cfg, hand, postset). LLM-rediscovered = LLM facts alone kill
but a NON-LLM fact also kills. Do NOT use --exclude-src for attribution (it removes hand/postset from NON-LLM and
inflates llm_unique); it is kept only for ablations.
usage: deep_cert.py [PROG...] [--depth K] [--jobs J] [--tag T] [--only-surv TAG] [--only-ids FILE.json] [--exclude-src a,b]   (resumable per program)
out:   formal/pc_deep/<tag>/<prog>.json, formal/pc_deep/<tag>/summary.json"""
import threading
import json, os, re, subprocess, sys, time, shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import pcprove

R = pcprove.R
AUX = '''  // aux monitor registers (deep_cert): previous pc and whether the previous cycle was out of reset
  reg [5:0] f_ppc = 0; reg [3:0] f_pdly = 0; reg f_pv = 0;
  always @(posedge clk) begin f_ppc <= c_pc; f_pdly <= c_dly; f_pv <= rst_n; end
  // 2026-11-14 (isa facts): previous-cycle operands of the instruction that just executed
  reg [7:0] f_px = 0, f_py = 0, f_pin = 0; reg f_plb = 0, f_psr = 0, f_ptxe = 0, f_pvv = 0, f_pvclr = 0;
  always @(posedge clk) begin f_px <= c_x; f_py <= c_y; f_pin <= pins_in; f_plb <= c_lb; f_psr <= soft_rst;
    f_ptxe <= txe; f_pvv <= viol_valid; f_pvclr <= viol_clr; end
'''
# golden-proof harness = pcprove harness + aux registers (old facts do not use them)
pcprove.HARNESS = pcprove.HARNESS.replace('`include "fw_common.vh"\n', '`include "fw_common.vh"\n' + AUX)
OLD = ('scripted', 'trace', 'llm_exp1', 'llm_trace')
LLM = ('llm_exp1', 'llm_trace', 'llm_surv', 'llm_postset', 'llm_d100', 'llm_v2', 'llm_v2cex', 'llm_multi')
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
    # 2026-11-19: a timeout no longer crashes the whole program run (v2d120 chk_uart died on TimeoutExpired after 3/8);
    # it is recorded as st=TIMEOUT (never a kill; never counts as 'NON-LLM does not kill', see llm_unique below)
    try:
        out = subprocess.run([pcprove.SBY, '-f', 'm.sby'], cwd=d, capture_output=True, text=True,
                             timeout=int(os.environ.get('DC_TIMEOUT', '7200'))).stdout
    except subprocess.TimeoutExpired as e:
        out = (e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or '')) + '\nTIMEOUT'
    if 'DONE (PASS' in out: st = 'PASS'
    elif out.endswith('TIMEOUT'): st = 'TIMEOUT'
    elif 'DONE (FAIL' in out: st = 'FAIL'
    else: st = 'ERROR'
    failed = sorted(set(re.findall(r'P_([A-Za-z0-9_+\-]+)', ' '.join(l for l in out.splitlines() if 'ssert' in l and 'fail' in l.lower()))))
    steps = re.findall(r'Checking assertions in step (\d+)', out)
    shutil.rmtree(d / 'm', ignore_errors=True)
    return dict(st=st, failed=failed, step=int(steps[-1]) if steps else None, secs=round(time.time() - t, 1),
                tail='' if st != 'ERROR' else out[-400:], **({'full': out[-6000:]} if st == 'ERROR' else {}))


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
    # 2026-11-07: unique assert names. Two sources (llm_surv, llm_postset) produced the same id, and the
    # duplicate `P_<id>` label made Yosys reject h.sv (chk_spi_mode0 golden ERROR in d80ps).
    seen, out = {}, []
    for f in F:
        f = dict(f); base = re.sub(r'\W', '_', f['id'])[:70]; i = base; n = 1
        while i in seen: n += 1; i = f'{base}_{n}'
        seen[i] = 1; f['id'] = i; out.append(f)
    return out


def golden_control(d, words, facts, depth, ref, tries=12):
    """Golden control run that cannot be killed by one bad fact: on a Yosys/SMT ERROR the offending assert
    (named in the error, or located by h.sv line) is dropped; on FAIL the failing facts are dropped (they are
    not invariants at this depth, whatever the k-induction gate said). Returns (result, kept, dropped)."""
    kept, dropped = list(facts), []
    for _ in range(tries):
        g = bmc(d, words, kept, depth, ref)
        if g['st'] == 'PASS': return g, kept, dropped
        bad = set()
        if g['st'] == 'FAIL': bad = set(g['failed'])
        else:
            log = (d / 'm' / 'logfile.txt')
            txt = g.get('full', '')
            bad |= set(re.findall(r'assertion `\\P_([A-Za-z0-9_]+)', txt))
            lines = (d / 'h.sv').read_text().splitlines()
            for ln in re.findall(r'h\.sv:(\d+)', txt):
                m = re.search(r'P_([A-Za-z0-9_]+):', lines[int(ln) - 1]) if int(ln) <= len(lines) else None
                if m: bad.add(m.group(1))
        if not bad: return g, kept, dropped
        dropped += [dict(id=f['id'], src=f['src'], why=g['st']) for f in kept if f['id'] in bad]
        kept = [f for f in kept if f['id'] not in bad]
        print('    golden', g['st'], '-> dropping', sorted(bad), flush=True)
    return g, kept, dropped


def kill(r):
    return r['st'] == 'FAIL' and bool(r['failed'])


def main():
    a = sys.argv[1:]; depth, jobs, tag, only, excl, onlyids = 80, 6, 'd80', None, set(), None
    for k in ('--depth', '--jobs', '--tag', '--only-surv', '--exclude-src', '--only-ids'):
        if k in a:
            i = a.index(k); v = a[i + 1]; del a[i:i + 2]
            if k == '--depth': depth = int(v)
            elif k == '--jobs': jobs = int(v)
            elif k == '--only-surv': only = v   # re-check only mutants that survived run <only> (e.g. after new facts)
            elif k == '--exclude-src': excl = {x.strip() for x in v.split(',') if x.strip()}
            elif k == '--only-ids': onlyids = json.load(open(v))   # {prog: [mutant ids]} e.g. re-attribution of earlier LLM-unique kills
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
        PART = OUT / f'{p}.partial.jsonl'; plock = threading.Lock()
        F = facts_for(p)
        if excl:
            F = [f for f in F if f.get('src') not in excl]
            print(p, 'excluded src', sorted(excl), 'remaining', len(F), flush=True)
        ref = R / 'formal/pc' / (p + '_trcomb') / 'prog_inv.vh'
        assert ref.exists(), ref
        sets = {'all': F, 'nonllm': [f for f in F if f['src'] not in LLM], 'scripted': [f for f in F if f['src'] == 'scripted'],
                'old': [f for f in F if f['src'] in OLD]}
        print(p, 'facts', {k: len(v) for k, v in sets.items()}, flush=True)

        gold, F, dropped = golden_control(R / 'formal/pc_deep/work' / tag / p / '_golden', list(words), F, depth, ref)
        print('  ', p, 'GOLDEN control (must PASS):', gold['st'], gold['failed'], gold['secs'], 's', 'dropped', len(dropped), flush=True)
        if gold['st'] != 'PASS':
            print('  ', p, 'GOLDEN control not PASS after dropping; program SKIPPED', gold.get('tail', ''), flush=True); continue
        sets = {'all': F, 'nonllm': [f for f in F if f['src'] not in LLM], 'scripted': [f for f in F if f['src'] == 'scripted'],
                'old': [f for f in F if f['src'] in OLD], 'llm': [f for f in F if f['src'] in LLM]}

        def one(m):
            mid, pc, w2, desc = m; mw = list(words); mw[pc] = w2 & 0xFFFF
            base = R / 'formal/pc_deep/work' / tag / p / mid.replace('+', 'p')
            rec = dict(id=mid, desc=desc)
            rec['all'] = bmc(base / 'all', mw, sets['all'], depth, ref)
            if kill(rec['all']):
                for s in ('nonllm', 'scripted', 'old', 'llm'):
                    ids = {f['id'] for f in sets[s]}
                    if ids & set(rec['all']['failed']):   # same counterexample already violates a fact in s
                        rec[s] = dict(st='FAIL', failed=sorted(ids & set(rec['all']['failed'])), step=rec['all']['step'], via='same-trace')
                    else:
                        rec[s] = bmc(base / s, mw, sets[s], depth, ref) if sets[s] else dict(st='EMPTY', failed=[])
            rec['killed'] = kill(rec['all'])
            # strict: LLM-unique only if the NON-LLM BMC finished with PASS (a TIMEOUT/ERROR there is undecided, not unique)
            rec['llm_unique'] = rec['killed'] and rec.get('nonllm', {}).get('st') == 'PASS'
            # LLM facts alone also kill, but some non-LLM fact (scripted/hand/postset/cfg) does too
            rec['llm_rediscovered'] = rec['killed'] and kill(rec.get('llm', {'st': 'x'})) and not rec['llm_unique']
            print('  ', p, mid, 'KILLED' if rec['killed'] else rec['all']['st'], 'step', rec['all']['step'],
                  'llm_unique' if rec['llm_unique'] else '', rec['all']['failed'][:4], rec['all']['secs'], 's', flush=True)
            with plock, open(PART, 'a') as fh: fh.write(json.dumps(rec) + '\n')   # 2026-11-16: per-mutant checkpoint
            return rec
        with ThreadPoolExecutor(jobs) as ex:
            ML = pcprove.mutants(src)
            if only:
                prev = json.load(open(R / 'formal/pc_deep' / only / f'{p}.json'))['mutants']
                sv = {m['id'] for m in prev if not m['killed']}; ML = [m for m in ML if m[0] in sv]
            if onlyids is not None:
                want = set(onlyids.get(p, [])); ML = [m for m in ML if m[0] in want]
                assert len(ML) == len(want), (p, want - {m[0] for m in ML})
            # 2026-11-16: resume from per-mutant checkpoint (the Nov 15-16 i2c_master run ended without its json)
            done = [json.loads(l) for l in open(PART)] if PART.exists() else []
            dids = {r['id'] for r in done}
            if done: print('  ', p, 'resuming,', len(dids), 'mutants already checkpointed', flush=True)
            M = done + list(ex.map(one, [m for m in ML if m[0] not in dids]))
        k = lambda s: sum(kill(m[s]) for m in M if s in m)
        sm = dict(program=p, depth=depth, golden_control=gold['st'], facts={s: len(v) for s, v in sets.items()}, mutants=len(M),
                  killed=k('all'), killed_nonllm=k('nonllm'), killed_scripted=k('scripted'), killed_old=k('old'), killed_llm=k('llm'),
                  llm_unique=sum(m['llm_unique'] for m in M), llm_rediscovered=sum(m.get('llm_rediscovered', False) for m in M),
                  golden_dropped=dropped, excluded_src=sorted(excl), errors=sum(m['all']['st'] == 'ERROR' for m in M),
                  secs=round(time.time() - t0, 1))
        of.write_text(json.dumps(dict(summary=sm, mutants=M), indent=1)); print(p, sm, flush=True)
    S = [json.load(open(f))['summary'] for f in sorted(OUT.glob('*.json')) if f.name != 'summary.json']
    tot = {k: sum(s.get(k, 0) for s in S) for k in ('mutants', 'killed', 'killed_nonllm', 'killed_scripted', 'killed_old', 'killed_llm', 'llm_unique', 'llm_rediscovered', 'errors')}
    (OUT / 'summary.json').write_text(json.dumps(dict(depth=depth, total=tot, per_program=S), indent=1)); print('SUMMARY', tot, flush=True)


if __name__ == '__main__':
    main()
