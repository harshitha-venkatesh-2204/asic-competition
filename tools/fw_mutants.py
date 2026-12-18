#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Firmware mutation test for one protocol program against its cocotb far-end model.

usage: fw_mutants.py <firmware.pe> <TESTMOD> <ENVVAR> [out.md]
Every instruction gets the applicable operator mutations (delay +-1, SET value flip, SET x/y
+-1, OUT msb/lsb swap, OUT od toggle, JMP condition -> always / next, IN pin +1, line deleted).
Each mutant is assembled, passed to the test module through ENVVAR, and run on the RTL.
A mutant is KILLED if any test in TESTMOD fails; a survivor is reported for triage.
"""
import os, re, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(__file__))
from peasm import assemble, AsmError

src_path, testmod, envvar = sys.argv[1:4]
out_md = sys.argv[4] if len(sys.argv) > 4 else None
root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
lines = open(src_path).read().splitlines()
golden = assemble('\n'.join(lines), depth=128)  # 128-word imem (PR #67); 64-word firmware is unaffected
PINS = {m.group(1): int(m.group(2)) for m in (re.match(r'^\.pin\s+(\w+)\s+(\d)', l.strip()) for l in lines) if m}
ONLY = os.environ.get('ONLY_OPS', '').split(',') if os.environ.get('ONLY_OPS') else None
# RERUN_SURVIVORS=<log of an earlier run>: only re-run the mutants that log reports as SURVIVED
RERUN = None
if os.environ.get('RERUN_SURVIVORS'):
    RERUN = {(int(m.group(1)), m.group(2)) for m in
             re.finditer(r"^\((\d+), '([^']+)', 'SURVIVED'", open(os.environ['RERUN_SURVIVORS']).read(), re.M)}


def code_lines():
    for i, raw in enumerate(lines):
        body = raw.split('#')[0]
        m = re.match(r'^(\s*\w+:)?(\s*)(.*?)\s*$', body)
        ins = m.group(3)
        if ins and not ins.startswith('.'):
            yield i, (m.group(1) or ''), ins


def variants(ins):
    d = re.search(r'\[(\d+)\]$', ins)
    base = ins[:d.start()].strip() if d else ins
    dv = int(d.group(1)) if d else 0
    for nd in (dv - 1, dv + 1):
        if 0 <= nd <= 15:
            yield f'dly{nd - dv:+d}', base + (f' [{nd}]' if nd else '')
    t = base.split()
    suf = f' [{dv}]' if dv else ''
    if t[0] == 'set' and t[1] in ('pin', 'oe'):
        yield 'setflip', ' '.join(t[:3] + [str(1 - int(t[3]))]) + suf
    if t[0] == 'set' and t[1] in ('x', 'y'):
        for k in (-1, 1):
            v = int(t[2]) + k
            if 0 <= v <= 127:
                yield f'set{k:+d}', f'{t[0]} {t[1]} {v}' + suf
    if t[0] == 'out':
        yield 'bitorder', ' '.join([w for w in t if w != 'msb'] + ([] if 'msb' in t else ['msb'])) + suf
        yield 'odflip', ' '.join([w for w in t if w != 'od'] + ([] if 'od' in t else ['od'])) + suf
    if t[0] == 'jmp' and len(t) == 3:
        yield 'jmpalways', f'jmp {t[2]}' + suf
        yield 'jmpnever', 'nop' + suf
    if t[0] in ('in', 'wait'):
        k = 1 if t[0] == 'in' else 2
        pn = int(t[k]) if t[k].isdigit() else PINS[t[k]]
        yield 'pin+1', ' '.join(t[:k] + [str((pn + 1) % 8)] + t[k + 1:]) + suf
    yield 'delete', None


JOBS = int(os.environ.get('JOBS', '1'))
FILTER = os.environ.get('COCOTB_TEST_FILTER')     # optional: only the tests for this protocol
results, jobs = [], []
for i, lab, ins in code_lines():
    for name, new in variants(ins):
        if ONLY and name not in ONLY:
            continue
        if RERUN is not None and (i + 1, name) not in RERUN:
            continue
        ml = list(lines)
        ml[i] = (lab + ' ' + new) if new is not None else (lab + ' nop' if lab else '')
        if new is None and not lab:
            ml[i] = ''
        try:
            w = assemble('\n'.join(ml), depth=128)
        except AsmError as e:
            results.append((i + 1, name, 'ASM-REJECT', str(e))); continue
        if w == golden:
            results.append((i + 1, name, 'IDENTICAL', '')); continue
        jobs.append((i + 1, name, ins, new, '\n'.join(ml) + '\n'))


def run(job):
    ln, name, ins, new, text = job
    tag = f'{envvar}_{ln}_{name}'
    with tempfile.NamedTemporaryFile('w', suffix='.pe', delete=False) as f:
        f.write(text)
    env = dict(os.environ, TESTMOD=testmod, SIM_BUILD=f'/tmp/fwmut/{tag}',
               RESULTS_XML=f'/tmp/fwmut/{tag}.xml', **{envvar: f.name})
    r = subprocess.run([sys.executable, 'run_cocotb.py'], cwd=os.path.join(root, 'test'),
                       env=env, capture_output=True, text=True)
    os.unlink(f.name)
    m = re.search(r'TESTS=(\d+) PASS=(\d+) FAIL=(\d+)', r.stdout + r.stderr)
    st = 'ERROR' if not m else ('SURVIVED' if m.group(3) == '0' else 'KILLED')
    res = (ln, name, st, ins + '  ->  ' + (new or '<deleted>'))
    print(res, flush=True)
    return res


os.makedirs('/tmp/fwmut', exist_ok=True)
from concurrent.futures import ThreadPoolExecutor
with ThreadPoolExecutor(JOBS) as ex:
    results += list(ex.map(run, jobs))
results.sort(key=lambda r: (r[0], r[1]))

real = [r for r in results if r[2] in ('KILLED', 'SURVIVED', 'ERROR')]
k = sum(r[2] == 'KILLED' for r in real)
summary = f'{os.path.basename(src_path)} vs {testmod}' + (f' [{FILTER}]' if FILTER else '') + f': {k}/{len(real)} mutants killed'
print(summary)
if out_md:
    with open(out_md, 'w') as f:
        f.write(f'# Firmware mutation run: {summary}\n\nGenerated by `tools/fw_mutants.py {" ".join(sys.argv[1:4])}`.\n\n')
        f.write('| line | operator | result | mutation |\n|---|---|---|---|\n')
        for r in results:
            f.write(f'| {r[0]} | {r[1]} | {r[2]} | `{r[3]}` |\n')
