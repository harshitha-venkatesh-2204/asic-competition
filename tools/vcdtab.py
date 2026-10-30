#!/usr/bin/env python3
"""Print selected signals of a VCD (e.g. an sby counterexample) per time step. No deps."""
import sys
ids, scope, vals, cur, rows, t = {}, [], {}, {}, [], None
for line in open(sys.argv[1]):
    w = line.split()
    if not w: continue
    if w[0] == '$scope': scope.append(w[2])
    elif w[0] == '$upscope': scope.pop()
    elif w[0] == '$var':
        name = '.'.join(scope + [w[4]])
        if any(name.endswith(p) for p in sys.argv[2:]): ids.setdefault(w[3], []).append(name)
    elif w[0][0] == '#':
        if t is not None: rows.append((t, dict(cur)))
        t = int(w[0][1:])
    elif w[0][0] in 'b':
        if w[1] in ids:
            for n in ids[w[1]]: cur[n] = hex(int(w[0][1:], 2)) if set(w[0][1:]) <= set('01') else w[0][1:]
    elif w[0][0] in '01xz' and w[0][1:] in ids:
        for n in ids[w[0][1:]]: cur[n] = w[0][0]
rows.append((t, dict(cur)))
names = sorted({n for v in ids.values() for n in v})
for n in names: print(f'{n[-40:]:>40}', ' '.join(f'{r.get(n,"?"):>5}' for _, r in rows))
