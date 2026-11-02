#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Unbounded equivalence of surviving USB mutants by Yosys equiv_* (structural matching + induction).

For each mutant id from tools/mutate_usb_auto.py: the original usb_dev (gold) and the mutated, renamed
copy (gate) are flattened; equiv_make pairs every same-named signal, equiv_simple/equiv_induct then try
to prove all pairs equal with SAT-based temporal induction. rst_n, en, ls, dp_i, dm_i are free inputs
in every step (so a mutated reset value is visible: the reset step breaks the induction).
PROVEN means every output and register of the mutant equals the original in every cycle, for every
input sequence starting from a common state (both designs are reset by the same async rst_n).
Anything else is reported NOT PROVEN (it may still be equivalent with a non-trivial state relation;
see formal/equiv/miter.sv + tools/equiv_usb_mutant.py for the PDR miter).
--ignore NAME[,NAME] excludes the named internal wire(s) (e.g. the mutated wire itself, rx.skew_tail) from
the pairing: they are then not compared, but every register and output still is, so PROVEN still means
the mutant is equivalent at the usb_dev boundary.
Usage: equiv_usb_induct.py [--ignore rx.skew_tail] A205 A206 ..."""
import re, subprocess, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mutate_usb_auto as M
muts = {m['id']: m for m in M.gen()}
YOSYS = '/home/box/oss-cad-suite/bin/yosys'

def one(mid, seq=10, ignore=()):
    m = muts[mid]; d = Path(tempfile.mkdtemp(prefix='eqi_' + mid + '_'))
    src = {f: (M.SRC / f).read_text() for f in M.FILES}
    t = src[m['file']]; mut = dict(src); mut[m['file']] = t[:m['start']] + m['new'] + t[m['end']:]
    for f in M.FILES:
        (d / f).write_text(src[f])
        (d / ('m_' + f)).write_text(re.sub(r'\b(usb_dev|usb_rx|usb_tx)\b', r'\1_m', mut[f]))
    script = f"""read_verilog usb_phy.v usb_dev.v m_usb_phy.v m_usb_dev.v
proc; flatten; opt_clean
hierarchy -check
async2sync
equiv_make {'-blacklist ignore.txt ' if ignore else ''}usb_dev usb_dev_m eq
hierarchy -top eq
equiv_simple -seq {seq}
equiv_induct -seq {seq}
equiv_status -assert
"""
    (d / 'ignore.txt').write_text(''.join(n + '\n' for n in ignore))
    (d / 'eq.ys').write_text(script)
    r = subprocess.run([YOSYS, '-q', '-l', 'eq.log', 'eq.ys'], cwd=d, capture_output=True, text=True)
    log = (d / 'eq.log').read_text()
    st = re.findall(r'Found (\d+) \$equiv cells.*?\n.*?Of those cells (\d+) are proven and (\d+) are unproven', log, re.S)
    res = 'PROVEN' if r.returncode == 0 else 'NOT PROVEN'
    return mid, res, (st[-1] if st else ''), str(d)

if __name__ == '__main__':
    a = sys.argv[1:]; ig = ()
    if '--ignore' in a:
        i = a.index('--ignore'); ig = tuple(a[i + 1].split(',')); del a[i:i + 2]
    for x in a:
        print(*one(x, ignore=ig), flush=True)
