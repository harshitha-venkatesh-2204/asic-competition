#!/usr/bin/env python3
"""Classify held-out v2 survivors (PE_MUTSET=v2) with the observable-output miter from mutant_equiv.py.

Survivors = mutants with killed=False in formal/pc_deep/<tag>/<prog>.json (default tag v2d80l, falling back
to v2d40 for programs the recheck has not finished). Same miter/classes as mutant_equiv.py:
DISTINGUISHABLE (BMC finds an output difference), EQUIV-PROVED (k-induction), EQUIV-BOUNDED, UNKNOWN.
Only EQUIV-PROVED is ever excluded from the denominator; EQUIV-BOUNDED stays a survivor.
Usage: PE_MUTSET=v2 mutant_equiv_v2.py [--tag v2d80l] [--depth 40] [--k 20] [--timeout 900] [progs...]
Output: formal/equiv_mut_v2/<prog>/<mutant>/ and formal/equiv_mut_v2/results_<progs>.json"""
import os, sys, json
os.environ.setdefault('PE_MUTSET', 'v2')
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mutant_equiv as me
R = me.R
a = sys.argv[1:]
tag = 'v2d80l'
if '--tag' in a: i = a.index('--tag'); tag = a[i + 1]; del a[i:i + 2]
def survivors():
    out = {}
    for p in me.PROGS:
        f = R / 'formal/pc_deep' / tag / f'{p}.json'
        if not f.exists(): f = R / 'formal/pc_deep/v2d40' / f'{p}.json'
        d = json.load(open(f))
        out[p] = [(m['id'], m.get('desc', '')) for m in d['mutants'] if not m['killed']]
    return out
me.survivors = survivors

# Wider observation set (2026-11-12): the original miter compares only pins/oe/viol/halted, which makes any
# mutant of a host-facing program (uart_rx: result is the RX FIFO byte + flag) look "equivalent". A control
# (uart_rx pc3_condsw, KILLED at depth 80) was EQUIV-PROVED by the narrow miter, so v2 uses this miter that also
# compares the host-visible FIFO status/data and the flag output.
M = me.MITER
M = M.replace("wire [5:0] apc, bpc; wire [15:0] ard, brd;",
  "wire [5:0] apc, bpc; wire [15:0] ard, brd;\n  wire atf, ate, are, arf, btf, bte, bre, brf, afl, bfl; wire [7:0] ard8, brd8;")
M = M.replace(".tx_full(), .tx_empty(), .rx_re(rx_re), .rx_rdata(), .rx_empty(), .rx_full()",
  ".tx_full(tf), .tx_empty(te), .rx_re(rx_re), .rx_rdata(rd8), .rx_empty(re), .rx_full(rf)")
M = M.replace(".flag()", ".flag(fl)")
M = M.replace("`define PORTS(o,e,h,v,c,p,r)", "`define PORTS(o,e,h,v,c,p,r,tf,te,rd8,re,rf,fl)")
M = M.replace("(`PORTS(ao,ae,ah,av,ac,apc,ard))", "(`PORTS(ao,ae,ah,av,ac,apc,ard,atf,ate,ard8,are,arf,afl))")
M = M.replace("(`PORTS(bo,be,bh,bv,bc,bpc,brd))", "(`PORTS(bo,be,bh,bv,bc,bpc,brd,btf,bte,brd8,bre,brf,bfl))")
M = M.replace("    M_halt: assert (ah == bh);",
  "    M_halt: assert (ah == bh);\n    M_flag: assert (afl == bfl);\n    M_fifo: assert (ate == bte && atf == btf && are == bre && arf == brf);\n    M_rxd:  assert (are || ard8 == brd8);")
assert M.count('M_fifo')==1 and 'rd8,re,rf,fl)' in M
me.MITER = M
me.OUT = R / 'formal' / os.environ.get('EQ_OUT', 'equiv_mut_v2w')
progs = [x for x in a if not x.startswith('--')]
sys.argv = [sys.argv[0]] + a
_orig = me.main
def main():
    me.main()
    s = me.OUT / 'results.json'
    if s.exists(): s.rename(me.OUT / f"results_{'_'.join(progs) or 'all'}.json")
if __name__ == '__main__':
    main()
