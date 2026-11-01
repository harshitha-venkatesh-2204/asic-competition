#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Checker mutants (Direction 1/2): plant bugs in the CHK/FUZZ RTL and in the checker
firmware, run the main + monitor cocotb suites, record which test kills each mutant.
Output: docs/checker_mutants.md"""
import os, re, subprocess, sys, time
from pathlib import Path
R = Path(__file__).resolve().parent.parent
M = [  # (id, path, old, new, description)
 ('R01', 'src/pe_core.v', "(csub == 2'd1 && ccode != 0 && pinv != arg[6])", "(csub == 2'd1 && pinv != arg[6])", 'TST (code 0) raises a violation'),
 ('R02', 'src/pe_core.v', "(csub == 2'd1 && ccode != 0 && pinv != arg[6])", "(csub == 2'd1 && ccode != 0 && pinv == arg[6])", 'EXPECT polarity inverted'),
 ('R03', 'src/pe_core.v', "if (!viol_valid) begin viol_valid", "if (1'b1) begin viol_valid", 'latch keeps the LAST, not the first violation'),
 ('R04', 'src/pe_core.v', "viol_ts <= ts; end", "viol_ts <= ts + 1'b1; end", 'timestamp off by one'),
 ('R05', 'src/pe_core.v', "if (viol_clr) begin viol_valid <= 0; viol_cnt <= 0; end", "if (1'b0) begin viol_valid <= 0; viol_cnt <= 0; end", 'host clear ignored'),
 ('R06', 'src/pe_core.v', "arg[5:0] : {3'b000, ccode}", "arg[5:0] : {3'b000, arg[2:0]}", 'violation code taken from the pin field'),
 ('R07', 'src/pe_core.v', "if (within_wait) stall = 1'b1;", "", 'WITHIN does not wait'),
 ('R08', 'src/pe_core.v', "lfsr[3:0] < fz_p", "lfsr[3:0] <= fz_p", 'fuzz probability off by 1/16'),
 ('R09', 'src/pe_core.v', "if (fz_hit) fz_cnt <= fz_cnt + 1'b1;", "fz_cnt <= fz_cnt + 1'b1;", 'fault counter counts every OUT'),
 ('R10', 'src/pe_core.v', "lfsr <= seed_nz;", "lfsr <= 16'hACE1;", 'host seed ignored'),
 ('R11', 'src/project.v', "mon ? 8'h00 :", "mon ? poe :", 'MONITOR mode still drives pins'),
 ('Z01', 'src/pe_core.v', "fz_drop = fz_hit && fz_k == 2'd2;", "fz_drop = fz_hit && fz_k == 2'd1;", 'FUZZ: kind decode, FLIPX acts as DROP'),
 ('Z02', 'src/pe_core.v', "if (gl_pend) begin pins_out[gl_pin]", "if (1'b0) begin pins_out[gl_pin]", 'FUZZ: GLITCH never restored (permanent flip)'),
 ('Z03', 'src/pe_core.v', "(out_ex || (set_ex && fz_k[0]))", "(out_ex || (1'b0 && fz_k[0]))", 'FUZZ: SET-pin faults not counted / LFSR not advanced'),
 ('Z04', 'src/pe_core.v', "arg[3] ^ (fz_hit && fz_k[0])", "arg[3] ^ (fz_hit)", 'FUZZ: kind 0 also corrupts SET (start/stop) bits'),
 ('Z05', 'src/pe_core.v', "gl_out <= arg[3];", "gl_out <= ~arg[3];", 'FUZZ: GLITCH on SET restores the wrong level'),
 ('Z06', 'src/pe_core.v', "pins_oe[pin] <= 1'b0; end\n", "pins_oe[pin] <= 1'b1; end\n", 'FUZZ: DROP drives low instead of releasing'),
 ('Z07', 'src/pe_core.v', "fz_k <= arg[5:4];", "fz_k <= 2'd0;", 'FUZZ: kind field ignored (always FLIP)'),
 ('Z08', 'src/pe_core.v', "gl_oe <= arg[4] ? ~obit_n : 1'b1;", "gl_oe <= 1'b1;", 'FUZZ: GLITCH restore of an open-drain OUT drives the pin'),
 ('F01', 'firmware/chk_uart.pe', "expect RX 1 2         # t=76 mid stop: framing\n", "nop\n", 'UART: framing check dropped (back-to-back path)'),
 ('F02', 'firmware/chk_uart.pe', "expect RX 0 1", "tst RX", 'UART: false-start code dropped'),
 ('F03', 'firmware/chk_uart.pe', "expect RX 1 3         # t=77", "nop                   # t=77", 'UART: late (fast-sender) window dropped'),
 ('F04', 'firmware/chk_uart.pe', "set x 6 [5]", "set x 6 [7]", 'UART: sampling point 2 ticks late'),
 ('F05', 'firmware/chk_i2c.pe', "expect SDA 0 5", "nop", 'I2C: NACK not checked'),
 ('F06', 'firmware/chk_i2c.pe', "viol 2\n        jmp idle\nrise", "nop\n        jmp idle\nrise", 'I2C: SDA change while SCL high (falling) not flagged'),
 ('F07', 'firmware/chk_i2c.pe', "expect SCL 1 1", "tst SCL", 'I2C: SDA fall with SCL low not flagged'),
 ('F08', 'firmware/chk_i2c.pe', "jmp !y start", "jmp start", 'I2C: repeated START accepted mid-byte'),
 ('F09', 'tools/gen_chk_spi.py', "wrap:   set x 7", "wrap:   set x 8", 'SPI: 9-bit bytes'),
 ('F10', 'tools/gen_chk_spi.py', "jmp !x top\n        viol 2", "jmp top\n        viol 2", 'SPI: bit count not checked at CS rise'),
 ('F11', 'tools/gen_chk_spi.py', "expect MOSI 0 3", "tst MOSI", 'SPI: hold check (MOSI=0) dropped'),
 ('F12', 'tools/gen_chk_spi.py', "expect SCK {cpol} 1\n        set x 0", "tst SCK\n        set x 0", 'SPI: CPOL at CS fall not checked'),
]
only = sys.argv[1:]
env = dict(os.environ, PATH='/home/box/venv312/bin:/home/box/oss-cad-suite/bin:' + os.environ['PATH'])
regen = lambda: subprocess.run([sys.executable, str(R / 'tools/gen_chk_spi.py')], check=True)
rows = []
for mid, f, old, new, desc in M:
    if only and mid not in only:
        continue
    p = R / f; orig = p.read_text()
    assert orig.count(old) == 1, (mid, 'pattern not unique', orig.count(old))
    p.write_text(orig.replace(old, new))
    try:
        if f.endswith('gen_chk_spi.py'):
            regen()
        t = time.time(); fails = []; err = False
        for mod in ('test_monitor', 'test'):
            out = subprocess.run([sys.executable, 'run_cocotb.py'], cwd=R / 'test', env=dict(env, TESTMOD=mod),
                                 capture_output=True, text=True, timeout=1500).stdout
            fails += re.findall(r'(test\w*\.\w+)\s+FAIL', out)
            err |= not re.search(r'TESTS=(\d+) PASS', out)
            if fails:
                break
        res = 'KILLED' if fails else ('BUILD ERROR' if err else 'SURVIVED')
        rows.append((mid, desc, res, ', '.join(fails)))
        print(mid, res, fails, f'{time.time()-t:.0f}s', flush=True)
    finally:
        p.write_text(orig)
        if f.endswith('gen_chk_spi.py'):
            regen()
k = sum(r[2] == 'KILLED' for r in rows)
with open(R / 'docs' / ('fuzzer_mutants.md' if only and all(m.startswith('Z') for m in only) else 'checker_mutants.md'), 'w') as fh:
    fh.write(f'# Checker mutants (Direction 1/2)\n\nGenerated by `tools/mutate_checkers.py`. '
             f'**{k}/{len(rows)} killed** by simulation (test_monitor, then the main suite).\n\n'
             '| id | planted bug | result | first failing tests |\n|---|---|---|---|\n')
    for r in rows:
        fh.write('| ' + ' | '.join(r) + ' |\n')
