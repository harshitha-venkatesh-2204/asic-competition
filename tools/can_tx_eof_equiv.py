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
usage: can_tx_eof_equiv.py [outdir]   (default build_eofeq/, report docs/can_tx_eof_equiv_1203.md)

SET=endcount (added 2026-12-05) instead checks the 6 older end-count survivors: the recessive-run
counter start value `set y 6` -> 5 and -> 7 at line 36 (lost on bits 1-7 of a byte), line 55 (lost
on bit 8 of a byte) and line 63 (ACK slot of the chip's own frame). It adds winners so that the chip
loses on bit 8 of a byte as well as on bits 1-7, at every byte alignment of the frame end
(default outdir build_eofeq_endcount/, report docs/can_tx_endcount_equiv_1205.md)."""
import os, sys, subprocess, json, collections
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(__file__))
from peasm import assemble
R = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SET = os.environ.get('SET', 'eof')
assert SET in ('eof', 'endcount', 'tail', 'startup'), SET
OUT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(R, {'eof': 'build_eofeq', 'endcount': 'build_eofeq_endcount', 'tail': 'build_eofeq_tail', 'startup': 'build_eofeq_startup'}[SET]))
BIN = '/home/box/oss-cad-suite/bin/'
os.makedirs(OUT, exist_ok=True)
src = open(os.path.join(R, 'firmware', 'can_tx.pe')).read().splitlines()


def edit(lineno, old, new):
    ml = list(src)
    assert old in ml[lineno - 1], (lineno, ml[lineno - 1])
    ml[lineno - 1] = ml[lineno - 1].replace(old, new)
    return ml


if SET == 'startup':
    # 2026-12-10: the 8 start-up and 3 open-drain survivors of the 56-word firmware (docs/fw_mutants_can_tx_1207.md)
    VARIANTS = [('golden', src)]
    for ln, old in ((24, 'set pin TXD 1'), (25, 'set oe TXD 1'), (26, 'pull'), (27, 'movy'), (28, 'pull'), (29, 'set x 6')):
        VARIANTS.append((f'L{ln} {old} dly+1', edit(ln, old, old + ' [1]')))
    VARIANTS.insert(3, ('L25 set oe TXD 1 deleted', edit(25, 'set oe TXD 1', '')))
    VARIANTS.insert(4, ('L25 set oe TXD 1 -> 0', edit(25, 'set oe TXD 1', 'set oe TXD 0')))
    for ln in (30, 41, 66):
        VARIANTS.append((f'L{ln} out TXD msb -> od', edit(ln, 'out TXD msb', 'out TXD msb od')))
    VARIANTS.append(('control: L72 set y 7 -> 6', edit(72, 'set y 7', 'set y 6')))
elif SET == 'tail':
    # 2026-12-09: the 3 survivors of the 56-word firmware at the end of the program (lines 79-80)
    VARIANTS = [('golden', src),
                ('L79 push -> push [1]', edit(79, 'push  ', 'push [1]')),
                ('L80 halt deleted (word 56 is HALT padding)', edit(80, 'halt  ', '')),
                ('L80 halt -> halt [1]', edit(80, 'halt  ', 'halt [1]')),
                ('control: L72 set y 7 -> 6', edit(72, 'set y 7', 'set y 6'))]
else:
    VARIANTS = [
        ('golden', src),
        ('L78 jmp x-- pad -> nop (= deleted)', edit(78, 'jmp x-- pad', 'nop')),
        ('L81 in RXD msb -> nop (= deleted)', edit(81, 'in RXD msb', 'nop')),
        ('L71 set y 7 -> 8', edit(71, 'set y 7', 'set y 8')),
        ('control: L71 set y 7 -> 6 (pre-fix)', edit(71, 'set y 7', 'set y 6')),
    ]
    if SET == 'endcount':
        VARIANTS = [('golden', src)] + [(f'L{ln} set y 6 -> {v}', edit(ln, 'set y 6', f'set y {v}'))
                                        for ln in (36, 55, 63) for v in (5, 7)]
        VARIANTS.append(('control: L71 set y 7 -> 6 (pre-fix)', edit(71, 'set y 7', 'set y 6')))

NC = len(VARIANTS)
# the mutation tool writes "deleted" as "<label>: nop" for a labelled line: check it is the same program
progs = []
for name, ml in VARIANTS:
    w = assemble('\n'.join(ml))
    progs.append(w + [0xE000] * (64 - len(w)))
if SET not in ('tail', 'startup'):
  assert assemble('\n'.join(edit(78, 'jmp x-- pad', 'nop'))) == assemble('\n'.join(
    [l if i != 77 else 'eof: nop' for i, l in enumerate(src)]))
elif SET == 'tail':   # deleting the last real word must equal the HALT padding the host loads
    assert progs[2] == progs[0], 'halt deleted should assemble to the same 64 words'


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


def lose_pos(w, chip=LOSE_CHIP):                     # host-stream bit index (pad included) of the lost bit
    a, b = stuff(frame(*chip)), stuff(frame(*w))
    i = next(i for i in range(len(a)) if a[i] == 1 and b[i] == 0)
    assert a[:i] == b[:i]
    return stream(*chip)[0] + i


SC = []
for c in CHIP:
    SC.append(('win', c, None))
for w in WIN:
    SC.append(('lost', LOSE_CHIP, w))
LOST_INFO = {str((LOSE_CHIP, w)): lose_pos(w) % 8 + 1 for w in WIN}
if SET == 'endcount':
    # 0x7F0 always loses on bits 1-7 of a byte (lostA, line 36); 0x7FF [55] can lose on bit 8 (lostB, line 55)
    LOSE_B = (0x7FF, [0x55])
    _padb = stream(*LOSE_B)[0]
    WINB, _seen = [], set()
    rng = random.Random(1205)
    for _ in range(200000):
        ident = rng.randrange(0x000, 0x7FF)
        d = [rng.choice([0x00, 0xFF, 0x0F, 0xF0, rng.randrange(256)]) for _ in range(rng.randrange(0, 9))]
        if lose_pos((ident, d), LOSE_B) % 8 != 7:
            continue
        res = (_padb + len(stuff(frame(ident, d))) + 1) % 8
        if res not in _seen:
            _seen.add(res); WINB.append((ident, d))
        if len(WINB) == 8:
            break
    assert len(WINB) == 8, len(WINB)
    WINB.sort(key=lambda w: (_padb + len(stuff(frame(*w))) + 1) % 8)
    for w in WINB:
        SC.append(('lost', LOSE_B, w))
        LOST_INFO[str((LOSE_B, w))] = lose_pos(w, LOSE_B) % 8 + 1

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
  reg [15:0] fw [0:%(NC)d*64-1];
  integer s, i, k, cyc, tsof, bitn, nb, done;
  reg [5:0] wa; reg we; reg [15:0] wd;
  reg other;
  wire [%(NC)d-1:0] txd, oe, hlt, flg, txf, rxe;
  wire [7:0] rd [0:%(NC)d-1];
  reg [%(NC)d-1:0] rre; reg [7:0] twd [0:%(NC)d-1]; reg [%(NC)d-1:0] twe;
  integer tptr [0:%(NC)d-1]; integer hc [0:%(NC)d-1];
  reg [%(NC)d-1:0] wsel;
  reg [31:0] th [0:%(NC)d-1]; reg [31:0] oh [0:%(NC)d-1]; reg [%(NC)d-1:0] st;
  genvar g;
  generate for (g = 0; g < %(NC)d; g = g + 1) begin : C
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
    for (k = 0; k < %(NC)d; k = k + 1) for (i = 0; i < 64; i = i + 1) begin
      @(negedge clk); wsel = 1 << k; we = 1; wa = i; wd = fw[k*64+i];
    end
    @(negedge clk); we = 0;
    for (s = 0; s < %(NS)d; s = s + 1) begin
      base = s * %(REC)d;
      @(negedge clk); srst = 1; run = 1; other = 1; @(negedge clk); srst = 0;
      for (k = 0; k < %(NC)d; k = k + 1) begin tptr[k] = 0; hc[k] = -1; th[k] = 0; oh[k] = 0; st[k] = 0; end
      tsof = -1; cyc = 0; done = 0;
      while (!done) begin
        @(negedge clk);
        // host: feed TX FIFO, drain RX FIFO (one byte per clock), log
        for (k = 0; k < %(NC)d; k = k + 1) begin
          twe[k] = 0; rre[k] = 0;
          if (!txf[k] && tptr[k] < mem[base]) begin twe[k] = 1; twd[k] = mem[base + 1 + tptr[k]]; tptr[k] = tptr[k] + 1; end
          if (!rxe[k]) begin rre[k] = 1; $display("B %%0d %%0d %%0d %%02x", s, k, cyc, rd[k]); end
        end
        for (k = 0; k < %(NC)d; k = k + 1) begin
          if (!st[k] && txd[k] == 0) st[k] = 1;
          if (st[k] && !hlt[k]) begin th[k] = (th[k] * 31 + txd[k] + 1) ^ (th[k] >> 7); oh[k] = (oh[k] * 31 + oe[k] + 1) ^ (oh[k] >> 7); end
        end
        if (tsof < 0 && txd[0] == 0) tsof = cyc;
        if (tsof >= 0) begin
          bitn = (cyc - tsof) / 16;
          other = mem[base + 64 + bitn];
          if (bitn >= mem[base + 500] && &hlt && &rxe) done = 1;
        end
        if (cyc > 12000) begin $display("T %%0d", s); done = 1; end
        for (k = 0; k < %(NC)d; k = k + 1) if (hlt[k] && hc[k] < 0) hc[k] = cyc;
        cyc = cyc + 1;
      end
      @(negedge clk); twe = 0; rre = 0;
      $display("E %%0d %%b %%b %%b%(HCF)s", s, flg, txd, oe%(HCA)s);
      for (k = 0; k < %(NC)d; k = k + 1) $display("H %%0d %%0d %%0d %%0d", s, k, th[k], oh[k]);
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
        f.write(TB % dict(REC=REC, NS=len(part), NC=NC, HCF=' %0d' * NC, HCA=''.join(f', hc[{k}]' for k in range(NC))))
    subprocess.run([BIN + 'iverilog', '-g2012', '-o', 'sim', 'tb.v', os.path.join(R, 'src/pe_fifo.v'),
                    os.path.join(R, 'src/pe_core.v')], cwd=d, check=True)
    out = subprocess.run([BIN + 'vvp', '-n', 'sim'], cwd=d, check=True, capture_output=True, text=True).stdout
    open(os.path.join(d, 'sim.log'), 'w').write(out)
    res = [dict(bytes=[[] for _ in range(NC)], times=[[] for _ in range(NC)], th=[0]*NC, oh=[0]*NC) for _ in part]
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
            res[s_]['halt'] = [int(v) for v in t[5:5 + NC]]
        elif t[0] == 'H':
            res[int(t[1])]['th'][int(t[2])] = int(t[3]); res[int(t[1])]['oh'][int(t[2])] = int(t[4])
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
            assert r['bytes'][0][:len(sb)] == sb and r['end'][0][NC - 1] == '0', ('golden readback', c, pat)
            ackb = r['bytes'][0][len(sb)] >> 7
            assert ackb == pat[0], ('ACK bit', c, pat)
            sanity['win'] += 1
        else:
            assert r['end'][0][NC - 1] == '1', ('golden flag', c, w, pat)
            sanity['lost'] += 1
        flg, txd, oe = r['end']
        # flag/txd/oe strings are MSB = core NC-1
        for k in range(1, NC):
            m, g0 = NC - 1 - k, NC - 1
            same = (r['bytes'][k] == r['bytes'][0] and flg[m] == flg[g0] and txd[m] == txd[g0]
                    and oe[m] == oe[g0])
            tal[(k, kind, cl)]['halt_delta %+d' % (r['halt'][k] - r['halt'][0])] += 1
            tr_same = r['th'][k] == r['th'][0]; oe_same = r['oh'][k] == r['oh'][0]
            tal[(k, kind, cl)]['bus_trace_same' if tr_same else 'bus_trace_diff'] += 1
            tal[(k, kind, cl)]['oe_trace_same' if oe_same else 'oe_trace_diff'] += 1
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
    summary = {'set': SET, 'variants': [v[0] for v in VARIANTS], 'lost_bit_in_byte': LOST_INFO, 'scenarios': len(rows), 'golden_sanity_ok': dict(sanity), 'chip_frames': CHIP, 'lose_chip': LOSE_CHIP, 'winners': WIN,
               'tally': {f'{VARIANTS[k][0]} | {kind} | {cl}': dict(v) for (k, kind, cl), v in sorted(tal.items())},
               'examples': {f'{VARIANTS[k][0]} | {kind} | {cl}': v for (k, kind, cl), v in sorted(examples.items())}}
    json.dump(summary, open(os.path.join(OUT, 'results.json'), 'w'), indent=1)
    print(json.dumps(summary['tally'], indent=1))
    print('scenarios', len(rows))
