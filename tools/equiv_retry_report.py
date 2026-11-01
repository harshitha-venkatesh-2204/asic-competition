#!/usr/bin/env python3
"""Append/refresh the timeout-retry section of docs/MUTANT_EQUIV.md from formal/equiv_mut_retry/retry.json."""
import json, collections
from pathlib import Path
R = Path(__file__).resolve().parents[1]; d = R / 'docs/MUTANT_EQUIV.md'
r = json.load(open(R / 'formal/equiv_mut_retry/retry.json')); c = collections.Counter(x['cls'] for x in r['results'])
s = d.read_text().split('\n## Timeout retry')[0].rstrip() + '\n'
s += f'''
## Timeout retry

The {len(r["results"])} UNKNOWN (timeout) cases were rerun with `EQ_RETRY=1` at a **shallower** depth {r["depth"]}, k={r["k"]} and a {r["timeout"]} s timeout (`logs/llm_exp4.sh`, `formal/equiv_mut_retry/retry.json`). Result: {dict(c)}.

EQUIV-BOUNDED here only means no difference within {r["depth"]} cycles, which is weaker than the main run's 60. These cases stay in the denominator. A case moves out of the denominator only if it reaches EQUIV-PROVED, and the sound revised rate changes only then.

| program | mutant | retry class | secs |
|---|---|---|---|
''' + '\n'.join(f'| {x["program"]} | `{x["mutant"]}` | {x["cls"]} | {x["secs"]} |' for x in sorted(r['results'], key=lambda x: (x['program'], x['mutant']))) + '\n'
d.write_text(s); print(dict(c))
