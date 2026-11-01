#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Systematic (automatically generated) operator mutation of the USB RTL (review weakness #10).

Unlike tools/mutate_usb.py (24 hand-written "LLM-style" bugs), this enumerates EVERY site of a fixed
set of mutation operators in src/usb_phy.v and src/usb_dev.v and runs the USB cocotb suite on each:
  ROR  == <-> !=,  >= -> >,  > -> >=          (the `<=` token is skipped: it is also non-blocking assign)
  LCR  && <-> ||
  LNEG delete a logical `!` (not part of `!=`)
  BNEG delete a bitwise `~`
  AOR  + <-> -
  CST  sized literal N'dV / N'hV / N'bV -> V+1 and V-1 (mod 2^N); 1'b0 <-> 1'b1
Excluded (not counted): comments, `ifdef FORMAL ... `endif blocks, port/reg declarations without logic.
Each mutant gets a private copy of src/ and its own build dir; NPROC workers run in parallel.
Stage 1 runs the 4 fast tests; only survivors of stage 1 run the full 7-test suite (a mutant is
KILLED if any test fails or times out, SURVIVED only if all 7 pass). Mutants that do not compile are
reported as STILLBORN and excluded from the kill rate.
Output: docs/usb_mutants_auto.md (+ docs/usb_mutants_auto.csv)."""
import csv, os, re, shutil, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
R = Path(__file__).resolve().parent.parent
SRC = Path(os.environ.get('MUT_SRC', R / 'src'))   # snapshot of src/ to mutate (default: the live tree)
FILES = ['usb_phy.v', 'usb_dev.v']
FAST = 'test_usb_fs_enumeration|test_usb_error_handling|test_usb_chapter9_requests|test_usb_bus_robustness'

def code_mask(text):
    """True for characters that are live (non-comment, non-FORMAL) code."""
    m = [True] * len(text); i = 0; n = len(text)
    while i < n:
        if text.startswith('//', i):
            j = text.find('\n', i); j = n if j < 0 else j
            for k in range(i, j): m[k] = False
            i = j
        elif text.startswith('/*', i):
            j = text.find('*/', i) + 2
            for k in range(i, j): m[k] = False
            i = j
        else:
            i += 1
    for mo in re.finditer(r'`ifdef FORMAL.*?`endif', text, re.S):
        for k in range(mo.start(), mo.end()): m[k] = False
    return m

def lit_mut(mo):
    w, base, v = int(mo.group(1)), mo.group(2).lower(), mo.group(3)
    val = int(v.replace('_', ''), {'d': 10, 'h': 16, 'b': 2}[base])
    out = []
    for nv in sorted({(val + 1) % (1 << w), (val - 1) % (1 << w)} - {val}):
        s = {'d': str(nv), 'h': format(nv, 'X'), 'b': format(nv, '0%db' % w)}[base]
        out.append((f"{w}'{base}{s}", f'CST {mo.group(0)}->{w}\'{base}{s}'))
    return out

def gen():
    muts = []
    for f in FILES:
        t = (SRC / f).read_text(); live = code_mask(t)
        def add(s, e, new, op):
            if not all(live[s:e]): return
            line = t.count('\n', 0, s) + 1
            ltxt = t.splitlines()[line - 1]
            # skip pure declarations (no logic on the line)
            if re.match(r'\s*(input|output|reg|wire)\b', ltxt) and '=' not in ltxt: return
            muts.append(dict(file=f, start=s, end=e, new=new, op=op, line=line))
        for mo in re.finditer(r'==|!=|>=|(?<![-=<>])>(?![=>])|&&|\|\||!(?!=)|~|(?<=[\w)\]} ])\+(?=[ \w({])|(?<=[\w)\]} ])-(?=[ \w({])', t):
            s, e, tok = mo.start(), mo.end(), mo.group(0)
            rep = {'==': [('!=', 'ROR ==->!=')], '!=': [('==', 'ROR !=->==')], '>=': [('>', 'ROR >=->>')],
                   '>': [('>=', 'ROR >->>=')], '&&': [('||', 'LCR &&->||')], '||': [('&&', 'LCR ||->&&')],
                   '!': [('', 'LNEG delete !')], '~': [('', 'BNEG delete ~')],
                   '+': [('-', 'AOR +->-')], '-': [('+', 'AOR -->+')]}[tok]
            if tok == '-' and t[s - 1:s] == '1' and t[s - 2:s - 1] == '5':
                pass
            # `[15 - x]` etc are fine; `[3:0]` has no +/-; skip `-` inside sized literals (none) and `->`
            for new, op in rep: add(s, e, new, op)
        for mo in re.finditer(r"(\d+)'([dhbDHB])([0-9a-fA-F_]+)", t):
            for new, op in lit_mut(mo): add(mo.start(), mo.end(), new, op)
    for i, m in enumerate(muts): m['id'] = 'A%03d' % (i + 1)
    return muts

RUNNER = r'''
import os, sys
from pathlib import Path
from cocotb_tools.runner import get_runner
src, bd, test_dir, filt, xml = sys.argv[1:6]
r = get_runner('icarus')
r.build(sources=[Path(src)/f for f in ('project.v','pe_core.v','pe_fifo.v','usb_phy.v','usb_dev.v','pe_mon.v') if (Path(src)/f).exists()] + [Path(test_dir)/'tb.v'],
        hdl_toplevel='tb', includes=[src], build_dir=bd, always=True, timescale=('1ns','1ps'))
r.test(hdl_toplevel='tb', test_module='test_usb', test_dir=test_dir, build_dir=bd, results_xml=xml,
       test_filter=(filt if filt != 'ALL' else None))
'''

def run_one(m, work):
    d = Path(tempfile.mkdtemp(prefix=m['id'] + '_', dir=work)); s = d / 'src'
    shutil.copytree(SRC, s)
    p = s / m['file']; t = p.read_text()
    p.write_text(t[:m['start']] + m['new'] + t[m['end']:])
    env = dict(os.environ, PATH='/home/box/venv312/bin:/home/box/oss-cad-suite/bin:' + os.environ['PATH'])
    env.pop('TESTMOD', None)
    res, fails, t0 = None, [], time.time()
    for stage, filt in ((1, FAST), (2, 'ALL')):
        try:
            out = subprocess.run([sys.executable, str(work / 'runner.py'), str(s), str(d / 'b'), str(R / 'test'), filt,
                                  str(d / 'r.xml')], env=env, capture_output=True, text=True, timeout=900)
            o = out.stdout + out.stderr
        except subprocess.TimeoutExpired:
            res, fails = 'KILLED', ['wallclock-timeout']; break
        fails = re.findall(r'test_usb\.(\w+)\s+FAIL', o)
        ok = re.search(r'TESTS=(\d+) PASS=(\d+) FAIL=(\d+)', o)
        if not ok:
            res = 'STILLBORN' if ('syntax error' in o or 'error' in o.lower() and 'iverilog' in o.lower()) else 'ERROR'
            fails = [o[-300:].replace('\n', ' ')] if res == 'ERROR' else []
            break
        if fails:
            res = 'KILLED'; break
        res = 'SURVIVED'
    m.update(result=res, fails=fails, stage=stage, secs=round(time.time() - t0))
    shutil.rmtree(d, ignore_errors=True)
    return m

def main():
    muts = gen()
    if len(sys.argv) > 1 and sys.argv[1] == '--list':
        for m in muts: print(m['id'], m['file'], m['line'], m['op'])
        print(len(muts)); return
    only = set(sys.argv[2:]) if len(sys.argv) > 2 and sys.argv[1] == '--only' else None
    if only: muts = [m for m in muts if m['id'] in only]
    work = Path(tempfile.mkdtemp(prefix='usbmut_'))
    (work / 'runner.py').write_text(RUNNER)
    nproc = int(os.environ.get('NPROC', '5')); done = []
    ctrl = run_one(dict(id='CTRL', file=FILES[0], start=0, end=0, new='', op='none', line=1), work)
    print('control (unmutated) run:', ctrl['result'], ctrl['secs'], 's', flush=True)
    assert ctrl['result'] == 'SURVIVED', 'unmutated design must pass the full suite'
    with ThreadPoolExecutor(nproc) as ex:
        for m in ex.map(lambda m: run_one(m, work), muts):
            done.append(m)
            print(m['id'], m['file'], m['line'], m['op'], m['result'], 'stage', m['stage'], m['secs'], 's', ','.join(m['fails'])[:120], flush=True)
    srcs = {f: (SRC / f).read_text().splitlines() for f in FILES}
    with open(R / 'docs' / 'usb_mutants_auto.csv', 'w', newline='') as fh:
        w = csv.writer(fh); w.writerow(['id', 'file', 'line', 'operator', 'result', 'killing_tests'])
        for m in done: w.writerow([m['id'], m['file'], m['line'], m['op'], m['result'], ' '.join(m['fails'])])
    k = sum(m['result'] == 'KILLED' for m in done); sv = [m for m in done if m['result'] == 'SURVIVED']
    sb = sum(m['result'] == 'STILLBORN' for m in done); er = sum(m['result'] == 'ERROR' for m in done)
    with open(R / 'docs' / 'usb_mutants_auto.md', 'w') as fh:
        fh.write(f'# Automated USB operator mutation ({time.strftime("%Y-%m-%d")})\n\n'
                 f'Generated by tools/mutate_usb_auto.py over src/usb_phy.v + src/usb_dev.v (FORMAL blocks and comments excluded).\n\n'
                 f'- mutants generated: {len(done)}\n- stillborn (do not compile, excluded): {sb}\n- harness errors: {er}\n'
                 f'- killed by the USB cocotb suite: {k}\n- survived: {len(sv)}\n'
                 f'- raw kill rate (killed / (killed + survived)): {k}/{k + len(sv)} = {100.0 * k / max(1, k + len(sv)):.1f} %\n\n'
                 '## Survivors\n\n| id | file:line | operator | source line |\n|---|---|---|---|\n')
        for m in sv:
            fh.write(f"| {m['id']} | {m['file']}:{m['line']} | {m['op']} | `{srcs[m['file']][m['line'] - 1].strip()[:110]}` |\n")
        fh.write('\nFull per-mutant results: docs/usb_mutants_auto.csv\n')
    print('KILLED', k, 'SURVIVED', len(sv), 'STILLBORN', sb, 'ERROR', er)

if __name__ == '__main__':
    main()
