#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Formal equivalence check of surviving USB mutants (tools/mutate_usb_auto.py) against the RTL.
Builds formal/equiv/<id>/ with the original usb_phy.v/usb_dev.v and a mutated, module-renamed copy,
and runs SymbiYosys on formal/equiv/miter.sv (abc pdr, wall-clock capped). Result per mutant:
  EQUIVALENT (unbounded PDR proof), NOT EQUIVALENT (counterexample trace = a distinguishing input),
  or UNKNOWN (cap hit).  Usage: equiv_usb_mutant.py [--static-ls] [--cap SECONDS] A073 A074 ..."""
import os, re, shutil, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mutate_usb_auto as M
R = M.R; E = R / 'formal' / 'equiv'
args = sys.argv[1:]; static = '--static-ls' in args; cap = 1800
if '--cap' in args: cap = int(args[args.index('--cap') + 1])
ids = [a for a in args if re.fullmatch(r'A\d+', a)]
muts = {m['id']: m for m in M.gen()}

def one(mid):
    m = muts[mid]; d = E / (mid + ('_ls' if static else '')); shutil.rmtree(d, ignore_errors=True); d.mkdir(parents=True)
    src = {f: (M.SRC / f).read_text() for f in M.FILES}
    t = src[m['file']]; mut = dict(src); mut[m['file']] = t[:m['start']] + m['new'] + t[m['end']:]
    for f in M.FILES:
        (d / f).write_text(src[f])
        (d / ('m_' + f)).write_text(re.sub(r'\b(usb_dev|usb_rx|usb_tx)\b', r'\1_m', mut[f]))
    shutil.copy(E / 'miter.sv', d / 'miter.sv')
    defs = '-DSTATIC_LS ' if static else ''
    (d / 'eq.sby').write_text(f"""[options]
mode prove
[engines]
abc pdr
[script]
read_verilog -sv usb_phy.v usb_dev.v m_usb_phy.v m_usb_dev.v
read -formal {defs}miter.sv
prep -top miter
[files]
usb_phy.v
usb_dev.v
m_usb_phy.v
m_usb_dev.v
miter.sv
""")
    t0 = time.time()
    env = dict(os.environ, PATH='/home/box/oss-cad-suite/bin:' + os.environ['PATH'])
    try:
        o = subprocess.run(['timeout', str(cap), 'sby', '-f', 'eq.sby'], cwd=d, env=env, capture_output=True, text=True).stdout
    except Exception as e:
        o = str(e)
    st = 'EQUIVALENT' if 'DONE (PASS' in o else ('NOT EQUIVALENT' if 'DONE (FAIL' in o else f'UNKNOWN (cap {cap} s)')
    return mid, st, round(time.time() - t0)

with ThreadPoolExecutor(int(os.environ.get('NPROC', '3'))) as ex:
    for mid, st, s in ex.map(one, ids):
        print(mid, muts[mid]['file'], muts[mid]['line'], muts[mid]['op'], st, f'{s}s', 'static-ls' if static else '', flush=True)
