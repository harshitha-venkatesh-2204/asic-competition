#!/usr/bin/env python3
"""Bounded equivalence triage of surviving pcprove mutants (miter on observable behaviour).

For each mutant that survives scripted ∪ LLM v2 ∪ targeted ∪ exp1 (docs/MUTANT_GAPS.md), build a miter:
two pe_core instances, golden firmware and mutant firmware, driven by the SAME free inputs every
cycle (pins_in, soft_rst, tx_we/tx_wdata, rx_re, viol_clr; run=1, clkdiv=0, same reset).
Observable outputs compared every cycle: pins_out & pins_oe (driven levels), pins_oe, viol_valid,
viol_code, halted. The cores' own internal assertions are removed (chformal) so only the miter is checked.

  DISTINGUISHABLE  BMC finds an input sequence where outputs differ within DEPTH cycles
                   -> the mutant is observably wrong; a property could catch it (uncaught gap).
  EQUIV-PROVED     k-induction proves the outputs never differ (true equivalent, sound to exclude).
  EQUIV-BOUNDED    no difference within DEPTH cycles, but not proved -> likely equivalent, NOT excluded.
  UNKNOWN          timeout/error.
Usage: mutant_equiv.py [--depth 40] [--k 20] [--timeout 900] [progs...]
Output: formal/equiv_mut/<prog>/<mutant>/ and formal/equiv_mut/results.json"""
import sys, json, re, subprocess, time, os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, str(Path(__file__).resolve().parent))
import pcprove
from peasm import assemble
R = Path(__file__).resolve().parents[1]
PROGS = "uart_tx uart_rx chk_uart i2c_master chk_i2c spi_mode0 chk_spi_mode0".split()
OUT = R / 'formal' / 'equiv_mut'
RETRY = os.environ.get('EQ_RETRY')  # rerun only UNKNOWN from results.json into formal/equiv_mut_retry/

MITER = '''`default_nettype none
module miter (input wire clk, rst_n, soft_rst, input wire tx_we, input wire [7:0] tx_wdata, input wire rx_re,
  input wire [7:0] pins_in, input wire viol_clr, input wire [15:0] seed);
  wire [7:0] ao, ae, bo, be; wire ah, bh, av, bv; wire [5:0] ac, bc;
  wire [5:0] apc, bpc; wire [15:0] ard, brd;
`define PORTS(o,e,h,v,c,p,r) .clk(clk), .rst_n(rst_n), .run(1'b1), .soft_rst(soft_rst), .clkdiv(16'd0), \\
    .imem_we(1'b0), .imem_waddr(6'd0), .imem_wdata(16'd0), .imem_raddr(p), .imem_rdata(r), \\
    .tx_we(tx_we), .tx_wdata(tx_wdata), .tx_full(), .tx_empty(), .rx_re(rx_re), .rx_rdata(), .rx_empty(), .rx_full(), \\
    .pins_in(pins_in), .pins_out(o), .pins_oe(e), .flag(), .halted(h), .pc(p), .viol_clr(viol_clr), .seed(seed), \\
    .viol_valid(v), .viol_code(c), .viol_pc(), .viol_ts(), .viol_cnt(), .fz_cnt(), \\
    .f_dly(), .f_x(), .f_y(), .f_lb(), .f_fz()
  pe_core   #(.AW(6)) A (`PORTS(ao,ae,ah,av,ac,apc,ard));
  pe_core_b #(.AW(6)) B (`PORTS(bo,be,bh,bv,bc,bpc,brd));
  always @(*) if (rst_n) begin
    M_pins: assert ((ao & ae) == (bo & be));
    M_oe:   assert (ae == be);
    M_viol: assert (av == bv && (!av || ac == bc));
    M_halt: assert (ah == bh);
  end
endmodule
'''
SBY = '''[tasks]
bmc
prove
[options]
bmc: mode bmc
bmc: depth {depth}
prove: mode prove
prove: depth {k}
[engines]
smtbmc yices
[script]
read_verilog -formal -DFW_HEX="a.hex" -DFW_HEX_B="b.hex" pe_fifo.v pe_core.v pe_core_b.v
chformal -assert -remove
chformal -cover -remove
read_verilog -formal -sv miter.sv
prep -top miter
memory_map
opt -fast
[files]
{src}/pe_fifo.v
{src}/pe_core.v
pe_core_b.v
miter.sv
a.hex
b.hex
'''

def survivors():
    out = {}
    for p in PROGS:
        c = json.load(open(R / 'formal/pc' / p / 'certificate.json'))
        k = {m['id'] for m in c['mutants'] if m['killed']}
        for t in ('v2_7b', 'v2_7b_tgt'):
            f = R / 'formal/pc_llm' / t / p / 'report.json'
            if f.exists(): k |= {m['id'] for m in json.load(open(f)).get('mutants', []) if m['killed']}
        f = R / 'formal/pc_llm/exp1' / p / 'report.json'
        if f.exists(): k |= {r['mutant'] for r in json.load(open(f))['records'] if r['killed']}
        out[p] = [(m['id'], m.get('desc', '')) for m in c['mutants'] if m['id'] not in k]
    return out

def hexw(words): return '\n'.join(f'{w:04x}' for w in words + [0xE000] * (64 - len(words))) + '\n'

def run(job):
    name, mid, desc, words, mw, depth, k, to = job
    d = OUT / name / mid; d.mkdir(parents=True, exist_ok=True)
    core = (R / 'src/pe_core.v').read_text()
    (d / 'pe_core_b.v').write_text(re.sub(r'\bmodule pe_core\b', 'module pe_core_b', core).replace('FW_HEX', 'FW_HEX_B'))
    (d / 'miter.sv').write_text(MITER); (d / 'a.hex').write_text(hexw(words)); (d / 'b.hex').write_text(hexw(mw))
    (d / 'm.sby').write_text(SBY.format(depth=depth, k=k, src=R / 'src'))
    t = time.time(); rec = dict(program=name, mutant=mid, desc=desc)
    try:
        r = subprocess.run([pcprove.SBY, '-f', 'm.sby', 'bmc'], cwd=d, capture_output=True, text=True, timeout=to)
        if 'DONE (FAIL' in r.stdout:
            m = re.search(r'Assert failed in miter: \S*?(M_\w+)', r.stdout) or re.search(r'(M_\w+)', r.stdout)
            st = re.search(r'BMC failed.*?step (\d+)|Assert failed .* step (\d+)', r.stdout)
            stp = re.findall(r'at step (\d+)|step (\d+)', r.stdout)
            rec.update(cls='DISTINGUISHABLE', diff=m.group(1) if m else '?')
        elif 'DONE (PASS' in r.stdout:
            try:
                r2 = subprocess.run([pcprove.SBY, '-f', 'm.sby', 'prove'], cwd=d, capture_output=True, text=True, timeout=to)
                rec['cls'] = 'EQUIV-PROVED' if 'DONE (PASS' in r2.stdout else 'EQUIV-BOUNDED'
            except subprocess.TimeoutExpired:
                rec['cls'] = 'EQUIV-BOUNDED'
        else:
            rec.update(cls='UNKNOWN', err=r.stdout[-400:])
    except subprocess.TimeoutExpired:
        rec['cls'] = 'UNKNOWN'; rec['err'] = 'timeout'
    rec['secs'] = round(time.time() - t, 1); print(name, mid, rec['cls'], rec.get('diff', ''), rec['secs'], flush=True)
    return rec

def main():
    a = sys.argv[1:]
    def opt(k, dflt):
        if k in a: i = a.index(k); v = a[i + 1]; del a[i:i + 2]; return int(v)
        return dflt
    depth, k, to = opt('--depth', 40), opt('--k', 20), opt('--timeout', 900)
    only = opt('--limit', 0)
    progs = [x for x in a if not x.startswith('--')] or PROGS
    surv = survivors(); jobs = []
    for name in progs:
        src = (R / 'firmware' / f'{name}.pe').read_text(); words = assemble(src)
        muts = {mid: (pc, w2) for mid, pc, w2, d in pcprove.mutants(src)}
        for mid, desc in surv[name]:
            pc, w2 = muts[mid]; mw = list(words); mw[pc] = w2 & 0xFFFF
            jobs.append((name, mid, desc, words, mw, depth, k, to))
    if only: jobs = jobs[:only]
    global OUT
    if RETRY:
        unk = {(r['program'], r['mutant']) for r in json.load(open(OUT / 'results.json'))['results'] if r['cls'] == 'UNKNOWN'}
        jobs = [j for j in jobs if (j[0], j[1]) in unk]; OUT = R / 'formal' / 'equiv_mut_retry'
    with ThreadPoolExecutor(int(os.environ.get('EQ_JOBS', 6))) as ex:
        recs = list(ex.map(run, jobs))
    cnt = {}
    for r in recs: cnt[r['cls']] = cnt.get(r['cls'], 0) + 1
    res = dict(depth=depth, k=k, timeout=to, counts=cnt, results=recs)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / ('results.json' if not (only or RETRY) else ('retry.json' if RETRY else 'smoke.json'))).write_text(json.dumps(res, indent=1)); print('COUNTS', cnt, flush=True)

if __name__ == '__main__':
    main()
