#!/usr/bin/env python3
"""Render selected pins from a simulation VCD as a PNG timing diagram.
usage: wave_png.py in.vcd out.png "title" dur_us[@start_us] label=sig[bit] ...   (sig = top-level tb signal, e.g. bus[0])
The window starts 2 us before the first edge of the first listed signal after reset and lasts dur_us.
VCDs come from:  cd test && VCD=/tmp/x.vcd COCOTB_TEST_FILTER=test_uart_tx python run_cocotb.py"""
import sys, re
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt

def parse(path, want):
    ids, scale, t, vals = {}, 1e-12, 0, {}
    depth, scope = 0, []
    with open(path) as f:
        for line in f:
            if line.startswith('$timescale'):
                m = re.search(r'(\d+)\s*(s|ms|us|ns|ps|fs)', line + next(f))
                scale = int(m.group(1)) * {'s': 1, 'ms': 1e-3, 'us': 1e-6, 'ns': 1e-9, 'ps': 1e-12, 'fs': 1e-15}[m.group(2)]
            elif line.startswith('$scope'): scope.append(line.split()[2])
            elif line.startswith('$upscope'): scope.pop()
            elif line.startswith('$var') and len(scope) == 1:
                p = line.split(); ids.setdefault(p[3], []).append(p[4]); vals[p[4]] = []
            elif line[0] == '#': t = int(line[1:]) * scale
            elif line[0] == 'b':
                v, i = line[1:].split()
                for n in ids.get(i, []): vals[n].append((t, v))
            elif line[0] in '01xz' and len(line.strip()) > 1:
                for n in ids.get(line[1:].strip(), []): vals[n].append((t, line[0]))
    return vals

def bit(changes, b):
    out = []
    for t, v in changes:
        v = v.rjust(b + 1, '0'); c = v[-1 - b]
        x = 1 if c == '1' else 0
        if not out or out[-1][1] != x: out.append((t, x))
    return out

vcd, png, title = sys.argv[1], sys.argv[2], sys.argv[3]
dur, _, start = sys.argv[4].partition('@')    # 'dur_us' or 'dur_us@start_us'
dur = float(dur) * 1e-6
specs = [a.split('=') for a in sys.argv[5:]]
vals = parse(vcd, None)
traces = []
for lab, s in specs:
    m = re.match(r'(\w+)\[(\d+)\]', s)
    traces.append((lab, bit(vals[m.group(1)], int(m.group(2)))))
rst = [t for t, v in vals['rst_n'] if v == '1']
t_rst = rst[0] if rst else 0
first = [t for t, _ in traces[0][1][1:] if t > t_rst]
t0 = float(start) * 1e-6 if start else max(0, (first[0] if first else 0) - 2e-6); t1 = t0 + dur
fig, ax = plt.subplots(figsize=(12, 0.7 * len(traces) + 1.2))
for k, (lab, tr) in enumerate(traces):
    y0 = (len(traces) - 1 - k) * 1.5
    xs, ys, last = [], [], tr[0][1] if tr else 0
    for t, v in tr:
        if t <= t0: last = v; continue
        if t >= t1: break
        xs += [t, t]; ys += [last, v]; last = v
    xs = [t0] + xs + [t1]; ys = [ys[0] if ys else last] + ys + [last]
    ax.plot([(x - t0) * 1e6 for x in xs], [y0 + y for y in ys], drawstyle='default', lw=1.3)
    ax.text(-0.01 * dur * 1e6, y0 + 0.4, lab, ha='right', va='center', fontsize=9)
ax.set_yticks([]); ax.set_xlabel('time (µs, window start = %.1f µs sim time)' % (t0 * 1e6))
ax.set_title(title); ax.set_xlim(0, dur * 1e6); ax.set_ylim(-0.4, 1.5 * len(traces) - 0.2)
for s in ('left', 'right', 'top'): ax.spines[s].set_visible(False)
fig.tight_layout(); fig.savefig(png, dpi=110)
print(png, 'window', round(t0 * 1e6, 2), 'us')
