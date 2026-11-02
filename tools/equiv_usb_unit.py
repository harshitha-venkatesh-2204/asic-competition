#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Unit-level (usb_rx or usb_tx) sequential equivalence of a usb_phy.v mutant, unbounded (abc pdr).
Miter: formal/equiv/miter_rx.sv / miter_tx.sv. The rx miter compares outputs only where usb_dev reads
them; the tx miter assumes what usb_dev is proven to guarantee (D4, D15). So PASS = EQUIVALENT at the
usb_dev boundary (assume-guarantee), FAIL = NOT EQUIVALENT at unit level (counterexample in the build
dir), else UNKNOWN. Build dirs: formal/equiv/unit_<id>/ (gitignored).
Usage: equiv_usb_unit.py [--cap SECONDS] rx|tx A073 A074 ..."""
import os, re, shutil, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mutate_usb_auto as M
E = M.R / 'formal' / 'equiv'
a = sys.argv[1:]; cap = 900
if '--cap' in a:
    i = a.index('--cap'); cap = int(a[i + 1]); del a[i:i + 2]
unit, ids = a[0], a[1:]
muts = {m['id']: m for m in M.gen()}
for mid in ids:
    m = muts[mid]; assert m['file'] == 'usb_phy.v', mid
    d = E / f'unit_{mid}'; shutil.rmtree(d, ignore_errors=True); d.mkdir(parents=True)
    t = (M.SRC / 'usb_phy.v').read_text()
    (d / 'usb_phy.v').write_text(t)
    (d / 'm_usb_phy.v').write_text(re.sub(r'\b(usb_rx|usb_tx)\b', r'\1_m', t[:m['start']] + m['new'] + t[m['end']:]))
    shutil.copy(E / f'miter_{unit}.sv', d / 'miter.sv')
    (d / 'eq.sby').write_text(f"""[options]
mode prove
[engines]
abc pdr
[script]
read_verilog -sv usb_phy.v m_usb_phy.v
read -formal miter.sv
prep -top miter_{unit}
[files]
usb_phy.v
m_usb_phy.v
miter.sv
""")
    t0 = time.time()
    env = dict(os.environ, PATH='/home/box/oss-cad-suite/bin:' + os.environ['PATH'])
    o = subprocess.run(['timeout', str(cap), 'sby', '-f', 'eq.sby'], cwd=d, env=env, capture_output=True, text=True).stdout
    st = 'EQUIVALENT' if 'DONE (PASS' in o else ('NOT EQUIVALENT' if 'DONE (FAIL' in o else f'UNKNOWN (cap {cap} s)')
    print(mid, unit, m['line'], m['op'], st, f'{round(time.time() - t0)}s', flush=True)
