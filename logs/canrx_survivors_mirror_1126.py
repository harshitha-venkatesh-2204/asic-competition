# Check the 10 surviving can_rx.pe mutants (docs/fw_mutants_can_rx.md) against the CHECKED Python mirror of the
# fw_can_rx.sby claims (tools/fwinv.py exact canrx). This is the mirror, not the SBY proof. Run from the repo root.
import sys, subprocess, os
sys.path.insert(0, 'tools'); from peasm import assemble
s0 = open('firmware/can_rx.pe').read()
muts = [('wait 0 RXD [1]', 'top:    wait 0 RXD ', 'top:    wait 0 RXD [1] '),
        ('set x 7 [11]', 'set x 7 [10]', 'set x 7 [11]'), ('set x 7 [9]', 'set x 7 [10]', 'set x 7 [9]'),
        ('set y 7', '        set y 6 ', '        set y 7 '),
        ('jmp x-- pad [1]', 'eof:    jmp x-- pad', 'eof:    jmp x-- pad [1]'),
        ('eof push [1]', '        push\n        jmp top', '        push [1]\n        jmp top'),
        ('jmp top [1]', '        jmp top\n', '        jmp top [1]\n'),
        ('pad: in RXD msb [1]', 'pad:    in RXD msb', 'pad:    in RXD msb [1]'),
        ('pad: in 2 msb', 'pad:    in RXD msb', 'pad:    in 2 msb'),
        ('jmp eof [1]', '        jmp eof', '        jmp eof [1]')]
for name, a, b in muts:
    assert s0.count(a) == 1, (name, s0.count(a))
    s = s0.replace(a, b); L = {}; w = assemble(s, labels_out=L); w += [0xE000] * (64 - len(w))
    d = '/tmp/rxsurv/' + ''.join(c if c.isalnum() else '_' for c in name); os.makedirs(d, exist_ok=True)
    open(f'{d}/can_rx.hex', 'w').write('\n'.join(f'{x:04x}' for x in w) + '\n')
    open(f'{d}/can_rx_labels.vh', 'w').write(''.join(f'`define FW_{k.upper()} {v}\n' for k, v in L.items()))
    r = subprocess.run([sys.executable, 'tools/fwinv.py', f'{d}/can_rx.hex', 'exact', 'canrx'], capture_output=True, text=True)
    last = (r.stdout + r.stderr).strip().splitlines()[-1]
    print(f'{name:22s} ->', 'mirror REJECTS: ' + last if r.returncode else 'mirror accepts (' + last.split(' ', 1)[1] + ')')
