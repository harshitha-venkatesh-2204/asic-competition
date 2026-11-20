#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Lockstep k-induction equivalence for v2 condsw survivors whose swapped condition is decided by a state
invariant (2026-11-18). Same miter as formal/equiv_mut_dead/chk_spi_mode0_v2 (golden core A vs mutant core B,
pins/oe/viol/halt compared, plus M_lock: pc, x, y, dly, lb, fz equal in every cycle), with the case-specific
strengthening invariant on the GOLDEN core as M_inv (e.g. "lb == 1 whenever pc is in {8,9,10}", because pc 7 is
`wait 1 SCL` and nothing in between writes lb, so `jmp top` and `jmp lb top` at pc 10 take the same branch).
A non-vacuity control (a killed v2 mutant of the same program) must FAIL the same miter.
usage: PE_MUTSET=v2 equiv_lbdead.py   -> formal/equiv_mut_dead/v2_lb/<prog>/<mutant>/, formal/equiv_mut_dead/v2_lb/results.json"""
import json, os, re, subprocess, sys
from pathlib import Path
os.environ.setdefault('PE_MUTSET', 'v2')
sys.path.insert(0, str(Path(__file__).resolve().parent))
import pcprove
R = pcprove.R
SRC = R / 'formal/equiv_mut_dead/chk_spi_mode0_v2/pc35_condsw'
OUT = R / 'formal/equiv_mut_dead/v2_lb'
# (program, mutant, invariant over the golden core (apc, flao = lb, fxao = x), why, role)
CASES = [
 ('i2c_master', 'pc10_condsw', '(apc != 8 && apc != 9 && apc != 10) || flao',
  'pc10 `jmp top` -> `jmp lb top`; pc7 `wait 1 SCL` leaves lb=1 and pc8-9 (`set oe`) do not write lb', 'target'),
 ('i2c_master', 'pc17_condsw', '(apc != 16 && apc != 17) || flao',
  'pc17 `jmp top` -> `jmp lb top`; pc15 `wait 1 SCL` leaves lb=1 and pc16 (`set oe`) does not write lb', 'target'),
 ('uart_rx', 'pc10_condsw', '(apc != 9 && apc != 10) || flao',
  'pc10 `jmp top` -> `jmp lb top`; pc8 `wait 1 RX` leaves lb=1 and pc9 (`flag 0`) does not write lb', 'target'),
 ('chk_uart', 'pc1_condsw', 'apc != 1 || flao',
  'pc1 `jmp start` -> `jmp lb start`; pc0 `wait 1 RX` leaves lb=1', 'target'),
 ('chk_uart', 'pc21_condsw', '(apc != 19 && apc != 20 && apc != 21) || flao',
  'pc21 `jmp top` -> `jmp lb top`; e3 (pc19) is only entered by `jmp lb e3` (lb=1) and pc19-20 (`viol`, `push`) do not write lb', 'target'),
 ('chk_i2c', 'pc28_condsw', '(apc != 26 && apc != 27 && apc != 28) || flao',
  'pc28 `jmp idle` -> `jmp lb idle`; rise (pc26) is only entered by pc16 `jmp lb rise` (lb=1) and pc26-27 (`jmp !y`, `viol`) do not write lb', 'target'),
 # 2026-11-19: i2c_master pc55 `jmp top` -> `jmp lb top` (aclk: pc52 `wait 1 SCL` sets lb, pc53-54 `set oe` keep it)
 ('i2c_master', 'pc55_condsw', '(apc != 53 && apc != 54 && apc != 55) || flao',
  'pc55 `jmp top` -> `jmp lb top`; pc52 `wait 1 SCL` leaves lb=1 and pc53-54 (`set oe`) do not write lb', 'target'),
 # 2026-11-19: i2c_master pc38 `set y 0` -> `set x 0`. y is 0 whenever pc 38 is entered (y is only set to 1 at pc36, which
 # jumps over pc38 to read, and pc48 `jmp y--` brings it back to 0; y-- saturates at 0, i2c_master has no WITHIN), so the
 # golden write is a no-op; the mutant's x=0 is overwritten by pc41 `set x 7` and pc39-40 (`set oe`) do not read x.
 # RELAXED lockstep: x / f_x may differ only while pc is 39, 40 or 41; every other flip-flop is locked in every cycle.
 ('i2c_master', 'pc38_xysw', 'fyao <= 1 && (apc == 37 || (apc >= 39 && apc <= 48) || fyao == 0)',
  'pc38 `set y 0` -> `set x 0`; y==0 at pc38 (golden write is a no-op) and x is dead until pc41 `set x 7`', 'target',
  {'x': 'apc == 39 || apc == 40 || apc == 41'}),
 ('i2c_master', 'pc36_xysw', 'fyao <= 1 && (apc == 37 || (apc >= 39 && apc <= 48) || fyao == 0)',
  'control for the relaxed pc38 miter: killed v2 mutant (`set y 1` -> `set x 1`), same invariant + relaxation - must FAIL', 'control',
  {'x': 'apc == 39 || apc == 40 || apc == 41'}),
 ('chk_uart', 'pc18_condsw', '(apc != 17 && apc != 18) || !flao',
  'control: lb=0 at pc18, so `jmp lb top` falls through into e3 (viol 3) - must FAIL', 'control'),
 ('i2c_master', 'pc4_condsw', '1', 'control: killed v2 mutant, must FAIL', 'control'),
]

SBY = """[tasks]
prove
[options]
prove: mode prove
prove: depth 12
[engines]
smtbmc yices
[script]
read_verilog -formal -DFW_HEX="a.hex" -DFW_HEX_B="b.hex" pe_fifo.v pe_core.v pe_core_b.v
chformal -assert -remove
chformal -cover -remove
proc
flatten
memory_map
opt_clean
expose -dff pe_core pe_core_b
read_verilog -formal -sv miter.sv
prep -top miter
opt -fast
[files]
/workspace/asic-competition/src/pe_fifo.v
/workspace/asic-competition/src/pe_core.v
pe_core_b.v
miter.sv
a.hex
b.hex
"""
INPUTS = {'clk', 'rst_n', 'run', 'soft_rst', 'clkdiv', 'imem_we', 'imem_waddr', 'imem_wdata', 'imem_raddr', 'tx_we', 'tx_wdata',
          'rx_re', 'pins_in', 'viol_clr', 'seed'}

def full_miter(d, inv, relax=None):
    """2026-11-18: FULL-state lockstep. `expose -dff` turns every flip-flop of both cores (incl. both FIFOs' memories and
    pointers, osr/isr, pcnt, lfsr, glitch state, viol registers) into a port; the miter asserts all of them equal in
    every cycle (M_lock) plus the case invariant M_inv on the golden core. k-induction then cannot start from states
    where hidden registers differ (the Nov 16 miter only locked pc/x/y/dly/lb/fz, which was enough for dead code only)."""
    import subprocess as sp
    sp.run(['yosys', '-q', '-p', f'read_verilog -formal -DFW_HEX="a.hex" -DFW_HEX_B="b.hex" {R}/src/pe_fifo.v {R}/src/pe_core.v pe_core_b.v; '
            'chformal -assert -remove; chformal -cover -remove; proc; flatten; memory_map; opt_clean; expose -dff pe_core pe_core_b; write_json ports.json'], cwd=d, check=True)
    P = json.load(open(d / 'ports.json'))['modules']['pe_core']['ports']
    outs = [(k, len(v['bits'])) for k, v in P.items() if v['direction'] == 'output' and k not in ('imem_rdata',)]
    esc = lambda k: (f'\\{k} ' if not re.fullmatch(r'[A-Za-z_]\w*', k) else k)
    nm = lambda k, s: 'w_' + s + '_' + re.sub(r'\W', '_', k)
    L = ['`default_nettype none',
         'module miter (input wire clk, rst_n, soft_rst, input wire tx_we, input wire [7:0] tx_wdata, input wire rx_re,',
         '  input wire [7:0] pins_in, input wire viol_clr, input wire [15:0] seed);']
    for k, w in outs:
        for s in 'ab': L.append(f'  wire [{w - 1}:0] {nm(k, s)};')
    for mod, s in (('pe_core', 'a'), ('pe_core_b', 'b')):
        conn = ['.clk(clk)', '.rst_n(rst_n)', ".run(1'b1)", '.soft_rst(soft_rst)', ".clkdiv(16'd0)", ".imem_we(1'b0)", ".imem_waddr(6'd0)",
                ".imem_wdata(16'd0)", ".imem_raddr(6'd0)", '.tx_we(tx_we)', '.tx_wdata(tx_wdata)', '.rx_re(rx_re)', '.pins_in(pins_in)',
                '.viol_clr(viol_clr)', '.seed(seed)'] + [f'.{esc(k)}({nm(k, s)})' for k, _ in outs]
        L.append(f'  {mod} {s.upper()} (' + ', '.join(conn) + ');')
    eq = ' && '.join(f'{nm(k, "a")} == {nm(k, "b")}' for k, _ in outs)
    sub = lambda e: e.replace('apc', 'w_a_pc').replace('flao', 'w_a_lb').replace('fxao', 'w_a_x').replace('fyao', 'w_a_y')
    relax = relax or {}
    # 2026-11-19 relaxed lockstep: register r (and its formal port f_r) may differ only while cond holds
    rel = {k: c for r, c in relax.items() for k in (r, 'f_' + r)}
    leq = ' && '.join((f'(({sub(rel[k])}) || {nm(k, "a")} == {nm(k, "b")})' if k in rel else f'{nm(k, "a")} == {nm(k, "b")}') for k, _ in outs)
    # both cores power up in the SAME (arbitrary) state: un-reset flip-flops (FIFO memories, osr/isr) may hold any
    # value, but the same value in A and B (two runs of one chip with the two firmware images)
    L += ['  reg f_init = 1;', '  always @(posedge clk) f_init <= 0;', f'  always @(*) if (f_init) assume ({eq});']
    # M_lock is asserted in EVERY cycle, also during reset (un-reset FIFO memories must stay equal through a reset too)
    L += [f'  always @(*) M_lock: assert ({leq});', '  always @(*) if (rst_n) begin', f'    M_inv:  assert ({sub(inv)});', '  end', 'endmodule', '']
    return '\n'.join(L)

def run(prog, mid, inv, relax=None):
    src = (R / 'firmware' / f'{prog}.pe').read_text(); words = pcprove.assemble(src)
    m = {k: (pc, w2) for k, pc, w2, _ in pcprove.mutants(src)}
    pc, w2 = m[mid]; mw = list(words); mw[pc] = w2 & 0xFFFF
    d = OUT / prog / mid.replace('+', 'p'); d.mkdir(parents=True, exist_ok=True)
    nA = len((SRC / 'a.hex').read_text().split())
    hx = lambda ws: '\n'.join(f'{x:04x}' for x in list(ws) + [0] * (nA - len(ws))) + '\n'
    (d / 'a.hex').write_text(hx(words)); (d / 'b.hex').write_text(hx(mw))
    (d / 'pe_core_b.v').write_text((SRC / 'pe_core_b.v').read_text())
    for f in d.glob('m_prove'): __import__('shutil').rmtree(f)
    (d / 'miter.sv').write_text(full_miter(d, inv, relax))
    (d / 'm.sby').write_text(SBY)
    r = subprocess.run(['sby', '-f', 'm.sby', 'prove'], cwd=d, capture_output=True, text=True, timeout=3600)
    (d / 'prove.log').write_text(r.stdout + r.stderr)
    bc = 'pass' if re.search(r'returned pass for basecase', r.stdout) else ('fail' if 'basecase' in r.stdout and 'FAIL' in r.stdout else '?')
    ind = 'pass' if re.search(r'returned pass for induction', r.stdout) else '?'
    ok = 'DONE (PASS' in r.stdout
    failed = re.findall(r'Assert failed in miter: (\S+)', r.stdout) or re.findall(r'(M_\w+)', ''.join(l for l in r.stdout.splitlines(True) if 'failed' in l))
    return dict(word=f'0x{words[pc]:04x} -> 0x{w2 & 0xFFFF:04x}', cls='EQUIV-PROVED' if ok else 'FAIL', basecase=bc, induction=ind,
                failed=sorted(set(failed))[:4])

if __name__ == '__main__':
    only = sys.argv[1:]
    res = []
    for case in CASES:
        prog, mid, inv, why, role = case[:5]; relax = case[5] if len(case) > 5 else None
        if only and f'{prog}/{mid}' not in only: continue
        r = dict(program=prog, mutant=mid, role=role, invariant=inv, why=why, **(dict(relax=relax) if relax else {}), **run(prog, mid, inv, relax))
        if role == 'control': r['cls'] = 'FAIL as expected' if r['cls'] == 'FAIL' else 'CONTROL PASSED (method unsound!)'
        res.append(r); print(json.dumps(r), flush=True)
    rf = OUT / 'results.json'
    if only and rf.exists():   # merge a partial re-run into the existing results
        keep = [x for x in json.load(open(rf))['results'] if f"{x['program']}/{x['mutant']}" not in only]; res = keep + res
    (OUT / 'results.json').write_text(json.dumps(dict(method='lockstep miter (smtbmc yices, k-induction k=12) as formal/equiv_mut_dead/chk_spi_mode0_v2, M_dead replaced by a case invariant M_inv on the golden core', date='2026-11-18', results=res), indent=1))
