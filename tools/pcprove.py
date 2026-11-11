#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Proof-carrying firmware (Direction 3).

For a firmware program, a PROPOSER emits candidate safety properties; this tool turns each
one into a SymbiYosys proof harness (formal/pc/<prog>/<id>.sv/.sby) around the real pe_core
RTL with the program in ROM, runs it, and classifies the property:
  PROVED   k-induction passed (holds for ALL reachable states, unbounded)
  REFUTED  BMC found a counterexample trace (property is false)
  BOUNDED  no counterexample up to the BMC depth, induction inconclusive (not accepted)
Accepted = PROVED. Accepted properties become the program's certificate
(formal/pc/<prog>/certificate.json), which `--mutants` re-checks against mutated programs.

PROPOSER: `scripted` - a deterministic rule-based proposer in this file that pattern-matches
the assembled program and also makes deliberately speculative guesses (marked guess=True),
standing in for an AI/LLM proposer. NO LLM or external API is used anywhere; the pipeline
accepts any proposer that emits the same JSON ({id, expr, why}) via --props FILE.

Scope (same as the other firmware proofs): run=1, clkdiv=0, host FIFO traffic, pins,
soft_rst, rst_n free; the coarse reachable-state invariant from tools/fwinv.py is asserted
alongside (never assumed) to strengthen induction.
usage: pcprove.py PROG [PROG...] [--mutants] [--depth K] [--props FILE]"""
import json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0, os.path.dirname(__file__))
from peasm import assemble

R = Path(__file__).resolve().parent.parent
SBY = '/home/box/oss-cad-suite/bin/sby'
DEPTH = 12
REF = []          # certified (original-program) reachable-state invariant, for mutant checks


def decode(words):
    ins = []
    for pc, w in enumerate(words):
        op, d, a = w >> 13, (w >> 9) & 15, w & 511
        ins.append(dict(pc=pc, op=op, d=d, arg=a, pin=a & 7))
    return ins


def scripted_proposer(src, words):
    """Rule-based stand-in for an AI proposer. Returns [{id, expr, why, guess}]."""
    I = decode(words); N = len(words); P = []
    add = lambda i, e, w, g=False: P.append(dict(id=i, expr=e, why=w, guess=g))
    add('pc_range', f'c_pc < {N}', 'PC stays inside the program')
    driven = {i['pin'] for i in I if i['op'] == 3 or (i['op'] == 4 and i['arg'] >> 7 == 1 and (i['arg'] >> 3) & 1)}
    for p in range(8):
        if p not in driven:
            add(f'pin{p}_never_driven', f'!c_oe[{p}]', f'no OUT / set oe 1 on pin {p}')
    if not any(i['op'] == 7 for i in I):
        add('never_halts', '!c_halted', 'no HALT instruction in the program')
    chk = [i for i in I if i['op'] == 6 and i['arg'] >> 7 in (1, 2) and (i['arg'] >> 3) & 7]
    vio = [i for i in I if i['op'] == 6 and i['arg'] >> 7 == 3 and not (i['arg'] >> 6) & 1]
    if not chk and not vio:
        add('no_violation', '!viol_valid', 'program has no EXPECT/WITHIN/VIOL with a code')
    else:
        codes = sorted({(i['arg'] >> 3) & 7 for i in chk} | {i['arg'] & 63 for i in vio})
        add('viol_code_set', '!viol_valid || ' + '(' + ' || '.join(f'viol_code == {c}' for c in codes) + ')',
            f'latched code is one the program can raise {codes}')
        pcs = sorted(i['pc'] for i in chk + vio)
        add('viol_pc_set', '!viol_valid || ' + '(' + ' || '.join(f'viol_pc == {c}' for c in pcs) + ')',
            'latched PC is a checking instruction')
        add('viol_code_nonzero', '!viol_valid || viol_code != 0', 'a latched violation has a code')
    if not any(i['op'] == 6 and i['arg'] >> 7 == 3 and (i['arg'] >> 6) & 1 for i in I):
        add('no_fuzz', 'fz_cnt == 0', 'no FUZZ instruction: no fault is ever injected')
    for reg, sub, mov in (('x', 2, 4), ('y', 3, 5)):
        if not any(i['op'] == 5 and i['arg'] >> 6 == mov for i in I):
            consts = [i['arg'] & 127 for i in I if i['op'] == 4 and i['arg'] >> 7 == sub]
            add(f'{reg}_bound', f'c_{reg} <= {max(consts, default=0)}', f'{reg} only loaded with constants')
    add('cert_state_space', 'f_ref', 'certificate: the control/pin state stays inside the original program\'s '
        'reachable set (tools/fwinv.py coarse); trivially PROVED on the original, re-checked on edits')
    add('dly_bound', f'c_dly <= {max(i["d"] for i in I)}', 'delay counter never exceeds the largest [d]')
    # --- speculative guesses (an AI proposer also guesses; the prover filters them)
    for p in sorted(driven):
        add(f'pin{p}_oe_sticky', f'!(c_pc > {max(i["pc"] for i in I if i["op"] == 4 and i["arg"] >> 7 == 1 and i["pin"] == p) if any(i["op"] == 4 and i["arg"] >> 7 == 1 and i["pin"] == p for i in I) else 0}) || c_oe[{p}]',
            f'guess: once past the last `set oe` on pin {p}, it stays an output', True)
    labels = {}
    assemble(src, labels_out=labels)
    for name, a in labels.items():
        nxt = I[a] if a < N else None
        if nxt and nxt['op'] == 1:
            add(f'idle_{name}_lb', f'!(c_pc == {a + 1} && c_dly == 0) || c_lb == {nxt["arg"] >> 8}',
                f'guess: after `wait` at {name}, lb holds the awaited level', True)
    for p in sorted(driven):
        sets = [i for i in I if i['op'] == 4 and i['arg'] >> 7 == 0 and i['pin'] == p]
        if sets and 'top' in labels:
            v = (sets[0]['arg'] >> 3) & 1
            add(f'pin{p}_idle_at_top', f'!(c_pc == {labels["top"]}) || c_out[{p}] == {v}',
                f'guess: pin {p} is at its idle level {v} whenever the loop restarts', True)
    return P


HARNESS = '''`default_nettype none
`define FW_FREE_VIOL
module pc_h (input wire clk, rst_n, run, soft_rst, input wire [15:0] clkdiv,
  input wire tx_we, input wire [7:0] tx_wdata, input wire rx_re, input wire [7:0] pins_in,
  input wire viol_clr, input wire [15:0] seed);
`include "fw_common.vh"
  always @(*) assume (run && clkdiv == 0);
`include "{inv}"
`include "ref_inv.vh"
  always @(*) if (rst_n) begin
    assert (f_inv);
    P_{pid}: assert ({expr});
  end
endmodule
'''
SBYT = '''[tasks]
bmc
prove
[options]
bmc: mode bmc
bmc: depth {depth}
prove: mode prove
prove: depth {kdepth}
[engines]
smtbmc yices
[script]
read_verilog -formal -DFW_HEX="prog.hex" pe_fifo.v pe_core.v
read_verilog -formal -sv h.sv
prep -top pc_h
memory_map
opt -fast
[files]
{src}/pe_fifo.v
{src}/pe_core.v
{root}/formal/fw_common.vh
h.sv
ref_inv.vh
prog.hex
{inv_path}
'''


def build_hex(words, d):
    d.mkdir(parents=True, exist_ok=True)
    (d / 'prog.hex').write_text('\n'.join(f'{w:04x}' for w in words + [0xE000] * (64 - len(words))) + '\n')
    out = subprocess.run([sys.executable, str(R / 'tools/fwinv.py'), str(d / 'prog.hex')], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    return d / 'prog_inv.vh'


def run_prop(d, inv, p, depth):
    pd = d / p['id']; pd.mkdir(parents=True, exist_ok=True)
    (pd / 'h.sv').write_text(HARNESS.format(inv='prog_inv.vh', pid=p['id'], expr=p['expr']))
    (pd / 'p.sby').write_text(SBYT.format(depth=depth, kdepth=4, root=R, src=os.environ.get('PC_SRC', str(R / 'src')), inv_path=inv))
    import shutil; shutil.copy(d / 'prog.hex', pd / 'prog.hex')
    ref = (REF[0] if REF else inv)
    (pd / 'ref_inv.vh').write_text(Path(ref).read_text().replace('wire f_inv', 'wire f_ref'))
    t = time.time()
    r = subprocess.run([SBY, '-f', 'p.sby', 'bmc'], cwd=pd, capture_output=True, text=True, timeout=1800)
    if 'DONE (PASS' not in r.stdout:
        st = 'REFUTED' if 'DONE (FAIL' in r.stdout else 'ERROR'
        if st == 'REFUTED' and 'f_inv' in r.stdout and f'P_{p["id"]}' not in r.stdout:
            st = 'INV-FAIL'
        return st, time.time() - t
    r = subprocess.run([SBY, '-f', 'p.sby', 'prove'], cwd=pd, capture_output=True, text=True, timeout=1800)
    return ('PROVED' if 'DONE (PASS' in r.stdout else 'BOUNDED'), time.time() - t


def prove_all(name, src, words, props, depth, tag=''):
    d = R / 'formal' / 'pc' / (name + tag)
    inv = build_hex(words, d)
    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(lambda p: run_prop(d, inv, p, depth), props))
    return [dict(p, status=s, secs=round(t, 1)) for p, (s, t) in zip(props, res)]


V2_CONDSWAP = {1: 2, 2: 1, 3: 4, 4: 3, 6: 7, 7: 6, 5: 0, 0: 5}   # !x<->x--, !y<->y--, txe<->!txe, lb<->always


def mutants_v2(src):
    """Held-out mutant set v2 (2026-11-10): operators NOT used by mutants() (v1), so no existing fact was
    tuned to these mutants. Each changes one instruction field: jump condition swapped to its sibling,
    jump target -1, loop constant -1, set x<->set y, set pin level flipped, wait polarity flipped,
    wait on the neighbour pin, delay -1, expect/within level flipped."""
    words = assemble(src); M = []
    for pc, w in enumerate(words):
        op, d, a = w >> 13, (w >> 9) & 15, w & 511
        if op == 0:
            c = (a >> 6) & 7
            M.append((f'pc{pc}_condsw', pc, (w & ~(7 << 6)) | (V2_CONDSWAP[c] << 6), 'jump condition swapped'))
            if (a & 63) > 0 and (a & 63) - 1 != pc:
                M.append((f'pc{pc}_jmp-1', pc, w - 1, 'jump target -1'))
        if op == 4 and a >> 7 in (2, 3):
            if a & 127:
                M.append((f'pc{pc}_const-1', pc, w - 1, 'loop constant -1'))
            M.append((f'pc{pc}_xysw', pc, w ^ (1 << 7), 'set x/y register swapped'))
        if op == 4 and a >> 7 == 0:
            M.append((f'pc{pc}_lvlflip', pc, w ^ (1 << 3), 'set pin level flipped'))
        if op == 1:
            M.append((f'pc{pc}_wpolflip', pc, w ^ (1 << 8), 'wait polarity flipped'))
            M.append((f'pc{pc}_wpin+1', pc, (w & ~7) | ((a + 1) & 7), 'wait on the wrong pin'))
        if d > 0:
            M.append((f'pc{pc}_dly-1', pc, w - (1 << 9), 'delay -1'))
        if op == 6 and a >> 7 in (1, 2) and ((a >> 3) & 7 or a >> 7 == 2):
            M.append((f'pc{pc}_elvlflip', pc, w ^ (1 << 6), 'expect/within level flipped'))
    return M


def mutants(src):
    """Program mutants: each changes one instruction field of the assembled program.
    PE_MUTSET=v2 in the environment selects the held-out v2 set (mutants_v2) instead."""
    if os.environ.get('PE_MUTSET') == 'v2':
        return mutants_v2(src)
    words = assemble(src); M = []
    for pc, w in enumerate(words):
        op, d, a = w >> 13, (w >> 9) & 15, w & 511
        if op == 4 and a >> 7 in (2, 3):
            M.append((f'pc{pc}_const+1', pc, w + 1, 'loop constant +1'))
        if op == 4 and a >> 7 == 1:
            M.append((f'pc{pc}_oe_pin+1', pc, (w & ~7) | ((a + 1) & 7), 'set oe on the wrong pin'))
        if op == 0 and (a & 63) + 1 < len(words):
            M.append((f'pc{pc}_jmp+1', pc, w + 1, 'jump target off by one'))
        if d and d < 15:
            M.append((f'pc{pc}_dly+1', pc, w + (1 << 9), 'delay +1'))
        if op == 6 and a >> 7 in (1, 2) and (a >> 3) & 7:
            M.append((f'pc{pc}_code', pc, w ^ (1 << 5), 'wrong violation code'))
    return M


def main():
    args = sys.argv[1:]
    depth = DEPTH
    if '--depth' in args:
        i = args.index('--depth'); depth = int(args[i + 1]); del args[i:i + 2]
    pfile = None
    if '--props' in args:
        i = args.index('--props'); pfile = args[i + 1]; del args[i:i + 2]
    do_mut = '--mutants' in args
    progs = [a for a in args if not a.startswith('--')]
    summary = {}
    for name in progs:
        src = (R / 'firmware' / f'{name}.pe').read_text(); words = assemble(src)
        props = json.load(open(pfile)) if pfile else scripted_proposer(src, words)
        res = prove_all(name, src, words, props, depth)
        acc = [r for r in res if r['status'] == 'PROVED']
        cert = dict(program=name, proposer='scripted (rule-based, no LLM/API)', depth=depth, results=res,
                    accepted=[r['id'] for r in acc], acceptance=f'{len(acc)}/{len(res)}')
        print(name, cert['acceptance'], {r['id']: r['status'] for r in res}, flush=True)
        if do_mut:
            REF[:] = [str(R / 'formal' / 'pc' / name / 'prog_inv.vh')]
            mres = []
            for mid, pc, w2, desc in mutants(src):
                mw = list(words); mw[pc] = w2 & 0xFFFF
                try:
                    rr = prove_all(name, src, mw, [dict(r) for r in acc], depth, tag='_mut')
                except AssertionError as e:
                    mres.append(dict(id=mid, desc=desc, killed=True, by=['fwinv:HALT/abstraction']))
                    continue
                by = [r['id'] for r in rr if r['status'] in ('REFUTED', 'INV-FAIL')]
                weak = [r['id'] for r in rr if r['status'] == 'BOUNDED']
                mres.append(dict(id=mid, desc=desc, killed=bool(by), by=by, induction_lost=weak))
                print('  ', mid, 'KILLED' if by else 'survived', by, flush=True)
            cert['mutants'] = mres
            cert['mutants_killed'] = f"{sum(m['killed'] for m in mres)}/{len(mres)}"
        REF.clear()
        (R / 'formal' / 'pc' / name).mkdir(parents=True, exist_ok=True)
        (R / 'formal' / 'pc' / name / 'certificate.json').write_text(json.dumps(cert, indent=1))
        summary[name] = cert
    return summary


if __name__ == '__main__':
    main()
