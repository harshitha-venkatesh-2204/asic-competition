#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Exhaustive end-of-frame check for the 4 can_tx.pe survivors of the 2026-12-01 EOF fix.

Simulates the real RTL (src/pe_core.v, iverilog) with 5 cores side by side: the golden firmware and
4 mutants (line 78 `jmp x-- pad` -> nop, which is also what "deleted" assembles to because the line
has a label; line 81 `in RXD msb` -> nop; line 71 `set y 7` -> 8; and the old pre-fix line 71
`set y 6` as a positive control that must differ). Every core gets the same host input and its own
bus RXD = own TXD AND other node. The other node either stays quiet (the chip wins) or sends a frame
with a lower ID (the chip loses arbitration and receives it). After the CRC delimiter of the frame on
the bus, ALL 2^12 levels of the next 12 bits are tried: ACK slot, ACK delimiter, EOF 1-7,
intermission 1-3. Host-visible output compared: the RX FIFO byte sequence (the host reads every byte
until HALT), FLAG and the final pin levels; the cycle each byte arrives and the HALT cycle are
reported separately.

Patterns are classed by what the ISO 11898-1 bus allows after a frame:
  legal      ACK delimiter, EOF 1-7, intermission 1-2 recessive (ACK slot and intermission 3 any;
             a dominant intermission-3 bit is the next frame's SOF)
  overload   ACK delimiter + EOF recessive, dominant in intermission 1 or 2 (an overload flag)
  form_err   dominant somewhere in ACK delimiter or EOF 1-7 (an error flag or a broken bus)
usage: can_tx_eof_equiv.py [outdir]   (default build_eofeq/, report docs/can_tx_eof_equiv_1203.md)"""
import os, sys, subprocess, json, collections
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(__file__))
from peasm import assemble
R = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
OUT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(R, 'build_eofeq'))
BIN = '/home/box/oss-cad-suite/bin/'
os.makedirs(OUT, exist_ok=True)
src = open(os.path.join(R, 'firmware', 'can_tx.pe')).read().splitlines()


def edit(lineno, old, new):
    ml = list(src)
    assert old in ml[lineno - 1], (lineno, ml[lineno - 1])
    ml[lineno - 1] = ml[lineno - 1].replace(old, new)
    return ml


VARIANTS = [
    ('golden', src),
    ('L78 jmp x-- pad -> nop (= deleted)', edit(78, 'jmp x-- pad', 'nop')),
    ('L81 in RXD msb -> nop (= deleted)', edit(81, 'in RXD msb', 'nop')),
    ('L71 set y 7 -> 8', edit(71, 'set y 7', 'set y 8')),
    ('control: L71 set y 7 -> 6 (pre-fix)', edit(71, 'set y 7', 'set y 6')),
]
# the mutation tool writes "deleted" as "<label>: nop" for a labelled line: check it is the same program
progs = []
for name, ml in VARIANTS:
    w = assemble('\n'.join(ml))
    progs.append(w + [0xE000] * (64 - len(w)))
assert assemble('\n'.join(edit(78, 'jmp x-- pad', 'nop'))) == assemble('\n'.join(
    [l if i != 77 else 'eof: nop' for i, l in enumerate(src)]))


# ---- CAN helpers (same as test/test_protocols.py)
def crc15(bits):
    crc = 0
    for b in bits:
        n = b ^ ((crc >> 14) & 1)
        crc = (crc << 1) & 0x7FFF
        if n:
            crc ^= 0x4599
    return crc


def frame(ident, data):
    bits = [0] + [(ident >> (10 - i)) & 1 for i in range(11)] + [0, 0, 0]
    bits += [(len(data) >> (3 - i)) & 1 for i in range(4)]
    for d in data:
        bits += [(d >> (7 - i)) & 1 for i in range(8)]
    c = crc15(bits)
    return bits + [(c >> (14 - i)) & 1 for i in range(15)]


def stuff(bits):
    out, run, last = [], 0, None
    for b in bits:
        out.append(b)
        run = run + 1 if b == last else 1
        last = b
        if run == 5:
            out.append(1 - b)
            last, run = 1 - b, 1
    return out


def stream(ident, data):
    bits = stuff(frame(ident, data)) + [1]          # SOF .. CRC delimiter
    pad = (-len(bits)) % 8
    allb = [1] * pad + bits
    return pad, len(bits), [int(''.join(map(str, allb[i:i + 8])), 2) for i in range(0, len(allb), 8)]


NB = 12                                              # bits enumerated after the CRC delimiter
def klass(p):                                        # p[0] = ACK slot .. p[11] = intermission 3
    if any(b == 0 for b in p[1:9]):
        return 'form_err'
    if p[9] == 0 or p[10] == 0:
        return 'overload'
    return 'legal'


# scenarios: (kind, chip frame, other node frame or None)
CHIP = [(0x123, [0x5A]), (0x6A5, [])]
LOSE_CHIP = (0x7F0, [0x01, 0x02])
WIN = []                                              # winners that cover all 8 byte alignments
import random
rng = random.Random(1203)
_pad = stream(*LOSE_CHIP)[0]
_seen = set()
for _ in range(20000):
    ident = rng.randrange(0x000, 0x7F0)
    d = [rng.choice([0x00, 0xFF, 0x0F, 0xF0, rng.randrange(256)]) for _ in range(rng.randrange(0, 9))]
    res = (_pad + len(stuff(frame(ident, d))) + 1) % 8
    if res not in _seen:
        _seen.add(res); WIN.append((ident, d))
    if len(WIN) == 8:
        break
WIN.sort(key=lambda w: (_pad + len(stuff(frame(*w))) + 1) % 8)
assert len(WIN) == 8
SC = []
for c in CHIP:
    SC.append(('win', c, None))
for w in WIN:
    SC.append(('lost', LOSE_CHIP, w))

REC = 512
recs = []
for kind, c, w in SC:
    pad, L, sb = stream(*c)
    hdr = [len(sb) - 1] + sb
    ob = [1] * 400
    if w is not None:
        wb = stuff(frame(*w)) + [1]
        ob[:len(wb)] = wb
        end = len(wb)
    else:
        end = L
    for p in range(1 << NB):
        pat = [(p >> (NB - 1 - i)) & 1 for i in range(NB)]
        o = list(ob)
        o[end:end + NB] = pat
        r = [0] * REC
        r[0] = len(hdr); r[1:1 + len(hdr)] = hdr; r[63] = pad
        r[64:64 + 400] = o
        r[500] = end + NB + 12                       # stop: bits after SOF
        recs.append((kind, c, w, pat, r))

TB = r'''`default_nettype none
module tb;
  reg clk = 0, rst_n = 0, srst = 0, run = 0;
  reg [8:0] mem [0:%(REC)d*%(NS)d-1];
  reg [15:0] fw [0:5*64-1];
  integer s, i, k, cyc, tsof, bitn, nb, done;
  reg [5:0] wa; reg we; reg [15:0] wd;
  reg other;
  wire [4:0] txd, oe, hlt, flg, txf, rxe;
  wire [7:0] rd [0:4];
  reg [4:0] rre; reg [7:0] twd [0:4]; reg [4:0] twe;
  integer tptr [0:4]; integer hc [0:4];
  reg [4:0] wsel;
  genvar g;
  generate for (g = 0; g < 5; g = g + 1) begin : C
    wire [7:0] po, poe;
    wire t = poe[0] ? po[0] : 1'b1;
    assign txd[g] = t;
    pe_core #(.AW(6)) u (.clk(clk), .rst_n(rst_n), .run(run), .soft_rst(srst), .clkdiv(16'd0),
      .imem_we(we && wsel[g]), .imem_waddr(wa), .imem_wdata(wd), .imem_raddr(6'd0), .imem_rdata(),
      .tx_we(twe[g]), .tx_wdata(twd[g]), .tx_full(txf[g]), .tx_empty(),
      .rx_re(rre[g]), .rx_rdata(rd[g]), .rx_empty(rxe[g]), .rx_full(),
      .pins_in({6'b0, t & other, t}), .pins_out(po), .pins_oe(poe), .flag(flg[g]), .halted(hlt[g]), .pc(),
      .viol_clr(1'b0), .seed(16'h1234), .viol_valid(), .viol_code(), .viol_pc(), .viol_ts(), .viol_cnt(),
      .fz_cnt(), .wait_stall());
    assign oe[g] = poe[0];
  end endgenerate
  always #5 clk = ~clk;
  integer base;
  initial begin
    $readmemh("scen.hex", mem);
    $readmemh("fw.hex", fw);
    we = 0; twe = 0; rre = 0; other = 1; wsel = 0;
    #12 rst_n = 1;
    for (k = 0; k < 5; k = k + 1) for (i = 0; i < 64; i = i + 1) begin
      @(negedge clk); wsel = 5'b1 << k; we = 1; wa = i; wd = fw[k*64+i];
    end
    @(negedge clk); we = 0;
    for (s = 0; s < %(NS)d; s = s + 1) begin
      base = s * %(REC)d;
      @(negedge clk); srst = 1; run = 1; other = 1; @(negedge clk); srst = 0;
      for (k = 0; k < 5; k = k + 1) begin tptr[k] = 0; hc[k] = -1; end
      tsof = -1; cyc = 0; done = 0;
      while (!done) begin
        @(negedge clk);
        // host: feed TX FIFO, drain RX FIFO (one byte per clock), log
        for (k = 0; k < 5; k = k + 1) begin
          twe[k] = 0; rre[k] = 0;
          if (!txf[k] && tptr[k] < mem[base]) begin twe[k] = 1; twd[k] = mem[base + 1 + tptr[k]]; tptr[k] = tptr[k] + 1; end
          if (!rxe[k]) begin rre[k] = 1; $display("B %%0d %%0d %%0d %%02x", s, k, cyc, rd[k]); end
        end
        if (tsof < 0 && txd[0] == 0) tsof = cyc;
        if (tsof >= 0) begin
          bitn = (cyc - tsof) / 16;
          other = mem[base + 64 + bitn];
          if (bitn >= mem[base + 500] && hlt == 5'b11111 && rxe == 5'b11111) done = 1;
        end
        if (cyc > 12000) begin $display("T %%0d", s); done = 1; end
        for (k = 0; k < 5; k = k + 1) if (hlt[k] && hc[k] < 0) hc[k] = cyc;
        cyc = cyc + 1;
      end
      @(negedge clk); twe = 0; rre = 0;
      $display("E %%0d %%b %%b %%b %%0d %%0d %%0d %%0d %%0d", s, flg, txd, oe, hc[0], hc[1], hc[2], hc[3], hc[4]);
    end
    $finish;
  end
endmodule
'''


def run_shard(j, part):
    d = os.path.join(OUT, f's{j}')
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, 'scen.hex'), 'w') as f:
        for (_, _, _, _, r) in part:
            f.write('\n'.join(f'{v:03x}' for v in r) + '\n')
    with open(os.path.join(d, 'fw.hex'), 'w') as f:
        f.write('\n'.join(f'{w:04x}' for p in progs for w in p) + '\n')
    with open(os.path.join(d, 'tb.v'), 'w') as f:
        f.write(TB % dict(REC=REC, NS=len(part)))
    subprocess.run([BIN + 'iverilog', '-g2012', '-o', 'sim', 'tb.v', os.path.join(R, 'src/pe_fifo.v'),
                    os.path.join(R, 'src/pe_core.v')], cwd=d, check=True)
    out = subprocess.run([BIN + 'vvp', '-n', 'sim'], cwd=d, check=True, capture_output=True, text=True).stdout
    open(os.path.join(d, 'sim.log'), 'w').write(out)
    res = [dict(bytes=[[] for _ in range(5)], times=[[] for _ in range(5)]) for _ in part]
    for line in out.splitlines():
        t = line.split()
        if not t:
            continue
        if t[0] == 'B':
            s_, k = int(t[1]), int(t[2])
            res[s_]['bytes'][k].append(int(t[4], 16)); res[s_]['times'][k].append(int(t[3]))
        elif t[0] == 'E':
            s_ = int(t[1])
            res[s_]['end'] = t[2:5]
            res[s_]['halt'] = [int(v) for v in t[5:10]]
        elif t[0] == 'T':
            res[int(t[1])]['timeout'] = True
    return res


if __name__ == '__main__':
    LIMIT = int(os.environ.get('LIMIT', '0'))
    todo = recs[:LIMIT] if LIMIT else recs
    J = int(os.environ.get('JOBS', '8'))
    parts = [todo[i::J] for i in range(J)]
    with ThreadPoolExecutor(J) as ex:
        outs = list(ex.map(lambda a: run_shard(*a), enumerate(parts)))
    rows = []
    for j, part in enumerate(parts):
        for (kind, c, w, pat, _), r in zip(part, outs[j]):
            rows.append((kind, c, w, pat, r))
    # tally: per variant, per (kind, class): equal output / differ; timing equal
    BITN = ['ACK delim'] + [f'EOF{i}' for i in range(1, 8)] + ['IM1', 'IM2', 'IM3']
    sanity = collections.Counter()
    tal = collections.defaultdict(lambda: collections.Counter())
    examples = {}
    for kind, c, w, pat, r in rows:
        assert 'end' in r and not r.get('timeout'), (kind, c, w, pat)
        cl = klass(pat)
        # sanity: golden behaves as the tests expect
        sb = stream(*c)[2]
        if kind == 'win':
            assert r['bytes'][0][:len(sb)] == sb and r['end'][0][4] == '0', ('golden readback', c, pat)
            ackb = r['bytes'][0][len(sb)] >> 7
            assert ackb == pat[0], ('ACK bit', c, pat)
            sanity['win'] += 1
        else:
            assert r['end'][0][4] == '1', ('golden flag', c, w, pat)
            sanity['lost'] += 1
        flg, txd, oe = r['end']
        # flag/txd/oe strings are MSB = core 4
        for k in range(1, 5):
            same = (r['bytes'][k] == r['bytes'][0] and flg[4 - k] == flg[4] and txd[4 - k] == txd[4]
                    and oe[4 - k] == oe[4])
            tsame = r['times'][k] == r['times'][0] and r['halt'][k] == r['halt'][0]
            key = (k, kind, cl)
            tal[key]['n'] += 1
            tal[key]['same' if same else 'diff'] += 1
            if same:
                tal[key]['timing_same' if tsame else 'timing_diff'] += 1
            if not same and (k, kind, cl) not in examples:
                examples[(k, kind, cl)] = dict(pat=''.join(map(str, pat)), golden=[f'{b:02x}' for b in r['bytes'][0]],
                                               mutant=[f'{b:02x}' for b in r['bytes'][k]], frame=c, winner=w)
            if not same:
                fb = tal[key]
                fb['diff, first dominant after ACK slot: ' + (BITN[pat[1:].index(0)] if 0 in pat[1:] else 'none')] += 1
    summary = {'scenarios': len(rows), 'golden_sanity_ok': dict(sanity), 'chip_frames': CHIP, 'lose_chip': LOSE_CHIP, 'winners': WIN,
               'tally': {f'{VARIANTS[k][0]} | {kind} | {cl}': dict(v) for (k, kind, cl), v in sorted(tal.items())},
               'examples': {f'{VARIANTS[k][0]} | {kind} | {cl}': v for (k, kind, cl), v in sorted(examples.items())}}
    json.dump(summary, open(os.path.join(OUT, 'results.json'), 'w'), indent=1)
    print(json.dumps(summary['tally'], indent=1))
    print('scenarios', len(rows))
