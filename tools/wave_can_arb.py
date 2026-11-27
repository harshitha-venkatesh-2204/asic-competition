#!/usr/bin/env python3
"""Render the CAN arbitration loss of test_can_tx_arbitration (first case: chip 0x123 vs node 0x122)
from a simulation VCD, with the bit grid and the losing bit marked. Nothing here is drawn by hand:
the two traces are the pad levels tb.bus[0] (chip TXD) and tb.bus[1] (the bus = RXD) from the VCD.
usage: wave_can_arb.py in.vcd out.png|out.svg ...
VCD: cd test && VCD=/tmp/can_arb.vcd COCOTB_TEST_FILTER=test_can_tx_arbitration TESTMOD=test_protocols python run_cocotb.py"""
import sys
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt

vcd, outs = sys.argv[1], sys.argv[2:]
scale, t, bus, ids = 1e-12, 0, [], set()
with open(vcd) as f:
    for line in f:
        if line.startswith('$timescale'):
            u = (line + next(f)).split()[1]
            scale = {'1ps': 1e-12, '1ns': 1e-9}.get(u, 1e-12)
        elif line.startswith('$var') and line.split()[4] == 'bus' and not ids: ids.add(line.split()[3])
        elif line[0] == '#': t = int(line[1:]) * scale * 1e6           # microseconds
        elif line[0] == 'b' and line.split()[1] in ids:
            v = line[1:].split()[0].rjust(8, '0'); bus.append((t, int(v[-1]), int(v[-2])))
sof = next(t for t, tx, rx in bus if t > 1 and tx == 0)                 # first SOF the chip drives
BIT = 8.0                                                               # 125 kbit/s
lost = next(t for (t, tx, rx), (tn, _, _) in zip(bus, bus[1:])        # chip recessive, bus dominant
            if t > sof and tx == 1 and rx == 0 and tn - t > 1.0)          # (for >1 us, not a 20 ns model delay)
k = round((lost - sof) / BIT)
t0, t1 = sof - BIT, sof + 20 * BIT
fig, ax = plt.subplots(figsize=(13, 3.2))
for row, (lab, i) in enumerate((('chip TXD (P0)', 1), ('CAN bus = RXD (P1)', 2))):
    y0 = 1.6 * (1 - row); xs, ys, last = [], [], 1
    for e in bus:
        if e[0] <= t0: last = e[i]; continue
        if e[0] >= t1: break
        xs += [e[0], e[0]]; ys += [last, e[i]]; last = e[i]
    xs = [t0] + xs + [t1]; ys = [ys[0] if ys else last] + ys + [last]
    ax.plot([x - sof for x in xs], [y0 + y for y in ys], lw=1.5)
    ax.text(-BIT - 0.6, y0 + 0.5, lab, ha='right', va='center', fontsize=10)
for b in range(0, 21):
    ax.axvline(b * BIT, color='0.85', lw=0.6, zorder=0)
for b in range(0, 20):
    ax.text(b * BIT + BIT / 2, 2.85, 'SOF' if b == 0 else str(b), ha='center', fontsize=7, color='0.4')
ax.axvspan(k * BIT, (k + 1) * BIT, color='tab:red', alpha=0.15)
ax.annotate('arbitration lost: chip sent recessive (1),\nread dominant (0) on its own readback',
            xy=((k + 0.5) * BIT, 0.0), xytext=((k + 2.2) * BIT, 0.25), fontsize=9,
            arrowprops=dict(arrowstyle='->', color='tab:red'))
ax.text((k + 1.2) * BIT, 2.15, 'chip released TXD for the rest of the frame (recessive);\n'
        'it keeps sampling and reads the winner\'s frame (0x122) from RXD', fontsize=8.5, color='tab:blue')
ax.set_title(f'CAN arbitration (RTL simulation, test_can_tx_arbitration): chip ID 0x123 vs node ID 0x122, '
             f'lost at bus bit {k} (last ID bit)', fontsize=10)
ax.set_yticks([]); ax.set_xlabel('µs after the start-of-frame edge (bit = 8 µs, 125 kbit/s; numbers = bus bit index)')
ax.set_xlim(-BIT, 20 * BIT); ax.set_ylim(-0.3, 3.1)
for s in ('left', 'right', 'top'): ax.spines[s].set_visible(False)
fig.tight_layout()
for o in outs: fig.savefig(o, dpi=110)
print(outs, 'SOF at %.2f us sim time; lost at bus bit %d (%.2f us)' % (sof, k, lost))
