#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Seeded-error study for the AI-assisted USB block (NumGate-style: plant the kinds of bugs an
LLM typically writes, then measure which verification layer catches each one).
Each mutant is applied to a copy of the source in place, the USB cocotb suite is run, the
source is restored. Output: docs/usb_mutants.md"""
import os, re, shutil, subprocess, sys, time
from pathlib import Path
R = Path(__file__).resolve().parent.parent
M = [  # (id, file, old, new, description)
 ('M01', 'usb_phy.v', "16'h8005 : 16'h0000);\n                  end", "16'h8001 : 16'h0000);\n                  end", 'RX CRC16 wrong polynomial'),
 ('M02', 'usb_phy.v', "(c5  == 5'b01100)", "(c5  == 5'b01101)", 'CRC5 wrong residual constant'),
 ('M03', 'usb_phy.v', "wire stuff = (ones == 3'd6);", "wire stuff = (ones == 3'd7);", 'TX stuffs after 7 ones (off-by-one)'),
 ('M04', 'usb_phy.v', "end else if (ones == 3'd6) begin          // stuffed", "end else if (ones == 3'd5) begin          // stuffed", 'RX de-stuffs after 5 ones'),
 ('M05', 'usb_phy.v', "if (!dbit) drv_k <= ~drv_k;", "if (dbit) drv_k <= ~drv_k;", 'NRZI polarity inverted in TX'),
 ('M06', 'usb_phy.v', "~c16[15 - {bi[0], bitc}]", "~c16[{bi[0], bitc}]", 'TX sends CRC16 LSB first'),
 ('M07', 'usb_phy.v', "drv_se0 <= (eopc != 2);", "drv_se0 <= (eopc == 0);", 'EOP with a single SE0 bit'),
 ('M08', 'usb_phy.v', "if (aft) begin", "if (1'b1) begin", 'RX CRC also covers the PID'),
 ('M09', 'usb_phy.v', "ones <= 1; bitc <= 0;", "ones <= 0; bitc <= 0;", 'stuff counter ignores the SYNC 1'),
 ('M10', 'usb_phy.v', "c16 <= 16'hffff; cnt <= last;", "c16 <= 16'h0000; cnt <= last;", 'TX CRC16 seeded with 0'),
 ('M11', 'usb_dev.v', "tog <= !tog;", "tog <= tog;", 'data toggle never flips'),
 ('M12', 'usb_dev.v', "new_addr <= b3[6:0]; set_addr <= 1;", "addr <= b3[6:0];", 'address applied before status stage'),
 ('M13', 'usb_dev.v', "{b2[2:0], b1[7]} == 4'd0", "1'b1", 'endpoint number not checked'),
 ('M14', 'usb_dev.v', "wire dj = ls ? (!dp_i && dm_i) : (dp_i && !dm_i);", "wire dj = (dp_i && !dm_i);", 'LS J/K polarity not swapped (RX)'),
 ('M15', 'usb_dev.v', "(b8 != 0 || b7 > {3'b0, size}) ? size : b7[4:0]", "size", 'wLength ignored'),
 # added after the line review (each re-introduces a bug the review fixed)
 ('M21', 'usb_dev.v', "== ~pid[7:4] && n != 0;", "== ~pid[7:4];", 'R1: zero-byte packet reuses stale PID'),
 ('M22', 'usb_dev.v', "if (b1 == 8'h80 && b2 == 8'h06", "if (b2 == 8'h06", 'R2: bmRequestType not checked'),
 ('M23', 'usb_dev.v', "else if (b1 == 8'h00 && b2 == 8'h09 && b3[7:1] == 0 && b4 == 0)", "else if (b1 == 8'h00 && b2 == 8'h09)", 'R5: SET_CONFIGURATION value not range-checked'),
 ('M16', 'usb_dev.v', "M_IN:      begin rpid <= tog ? 4'hB : 4'h3; rlen <= chunk; rcrc <= 1; sent <= chunk; await_ack <= 1; end",
         "M_IN:      begin rpid <= tog ? 4'hB : 4'h3; rlen <= chunk; rcrc <= 1; sent <= chunk; await_ack <= 1; ptr <= ptr + {2'b0, chunk}; end", 'advance on IN instead of on ACK'),
 ('M17', 'usb_dev.v', "n == 4'd3 && crc5_ok &&", "n == 4'd3 &&", 'token CRC5 not checked'),
 ('M18', 'usb_dev.v', "is_data && crc16_ok &&", "is_data &&", 'data CRC16 not checked'),
 ('M19', 'usb_dev.v', "if (ta == {last, 1'b0} + {2'b0, last}) begin", "if (1'b1) begin", 'no bus turnaround delay'),
 ('M20', 'usb_phy.v', "if (zeros >= 3'd3) begin", "if (zeros >= 3'd7) begin", 'SYNC hunt needs all 7 zeros'),
 # added 2026-10-30 (iteration 3): re-introduces the RX double-resync on a skewed D+/D- edge
 ('M24', 'usb_phy.v', "wire edge_ = (line != pline) && !skew_tail;", "wire edge_ = (line != pline);", 'RX resyncs twice on a skewed J/K edge'),
]
env = dict(os.environ, TESTMOD='test_usb', PATH='/home/box/venv312/bin:/home/box/oss-cad-suite/bin:' + os.environ['PATH'])
rows = []
for mid, f, old, new, desc in M:
    p = R / 'src' / f; orig = p.read_text()
    assert orig.count(old) == 1, (mid, 'pattern not unique')
    p.write_text(orig.replace(old, new))
    try:
        t = time.time()
        out = subprocess.run([sys.executable, 'run_cocotb.py'], cwd=R / 'test', env=env,
                             capture_output=True, text=True, timeout=900).stdout
        fails = re.findall(r'test_usb\.(\w+)\s+FAIL', out)
        ok = re.search(r'TESTS=(\d+) PASS=(\d+) FAIL=(\d+)', out)
        res = 'KILLED by sim' if fails else ('SURVIVED' if ok else 'BUILD ERROR')
        rows.append((mid, desc, res, ', '.join(fails)))
        print(mid, res, fails, f'{time.time()-t:.0f}s', flush=True)
    finally:
        p.write_text(orig)
(R / 'docs').mkdir(exist_ok=True)
with open(R / 'docs' / 'usb_mutants.md', 'w') as fh:
    fh.write('| id | seeded error | simulation result | failing tests |\n|---|---|---|---|\n')
    for r in rows:
        fh.write('| ' + ' | '.join(r) + ' |\n')
k = sum(r[2].startswith('KILLED') for r in rows)
print(f'{k}/{len(rows)} mutants killed by simulation')
