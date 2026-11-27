#!/bin/bash
# Negative control for a firmware proof: usage negctl.sh <name> <monitor> <python-expr on the source text s> [harness]
# (harness defaults to <name>: formal/fw_<harness>.sby/.sv prove the firmware firmware/<name>.pe)
# The mutated firmware's invariant is regenerated as the plain reachable set (FWINV_NOCHECK=1),
# then formal/fw_<name>.sby prove must FAIL. Examples (both FAIL as expected, 2026-11-20):
#   ./negctl.sh swd  swd  "s.replace('        jmp trn               # X = 0', '        jmp top')"
#   ./negctl.sh jtag jtag "s.replace('        out TMS               # ... and TMS\n        in TDO', '        in TDO\n        out TMS')"
set -e
cd "$(dirname "$0")/.."
N=$1; MON=$2; EXPR=$3; H=${4:-$1}
T=$(mktemp -d); cp -r src "$T"/; mkdir -p "$T/formal/fw"
cp formal/fw_$H.sv formal/fw_$H.sby formal/fw_common.vh "$T/formal/"
python3 - "$T" "$N" "$EXPR" <<'PY'
import sys; sys.path.insert(0, 'tools'); from peasm import assemble
T, N, E = sys.argv[1:4]
s0 = open(f'firmware/{N}.pe').read(); s = s0; s = eval(E)
assert s != s0, 'mutation did not apply'
L = {}; w = assemble(s, labels_out=L); w += [0xE000] * (64 - len(w))
open(f'{T}/formal/fw/{N}.hex', 'w').write('\n'.join(f'{x:04x}' for x in w) + '\n')
open(f'{T}/formal/fw/{N}_labels.vh', 'w').write(''.join(f'`define FW_{k.upper()} {v}\n' for k, v in L.items()))
PY
python3 tools/fwinv.py "$T/formal/fw/$N.hex" exact $MON 2>&1 | tail -1 || true
FWINV_NOCHECK=1 python3 tools/fwinv.py "$T/formal/fw/$N.hex" exact $MON
cd "$T/formal"
if sby -f fw_$H.sby prove > negctl.log 2>&1; then echo "NEGCTL UNEXPECTED PASS"; exit 1; fi
# a tool ERROR (e.g. yosys giving up on a huge invariant) is not a failed proof: require a failed assertion
if ! grep -qE "failed assertion" negctl.log; then grep -E "DONE|ERROR" negctl.log | tail -2; echo "NEGCTL $H INCONCLUSIVE: no failed assertion ($T)"; exit 2; fi
grep -E "failed assertion" negctl.log | head -2; echo "NEGCTL $H FAILED AS EXPECTED ($T)"
