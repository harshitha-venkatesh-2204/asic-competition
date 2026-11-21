#!/bin/bash
# Negative control for fw_swd.sby: the read path skips its final turnaround (`jmp trn` -> `jmp top`),
# so the next packet can drive SWDIO one edge after the target's parity bit. The invariant is
# regenerated as the plain reachable set (FWINV_NOCHECK=1); the proof must FAIL on S4.
set -e
cd "$(dirname "$0")/.."
T=$(mktemp -d); cp -r formal/fw_swd.sv formal/fw_swd.sby formal/fw_common.vh src "$T"/; mkdir -p "$T/formal/fw"
sed 's/^        jmp trn               # X = 0$/        jmp top               # NEGCTL: no turnaround/' firmware/swd.pe > "$T/swd.pe"
grep -q NEGCTL "$T/swd.pe"
python3 - "$T" <<'PY'
import sys; sys.path.insert(0, 'tools'); from peasm import assemble
T = sys.argv[1]; w = assemble(open(T + '/swd.pe').read()); w += [0xE000] * (64 - len(w))
open(T + '/formal/fw/swd.hex', 'w').write('\n'.join(f'{x:04x}' for x in w) + '\n')
open(T + '/formal/fw/swd_labels.vh', 'w').write('')
PY
FWINV_NOCHECK=1 python3 tools/fwinv.py "$T/formal/fw/swd.hex" exact swd
cd "$T/formal" && cp ../fw_swd.sv ../fw_swd.sby ../fw_common.vh . && sed -i 's#\.\./src/#../src/#' fw_swd.sby
if sby -f fw_swd.sby prove > negctl.log 2>&1; then echo "NEGCTL UNEXPECTED PASS"; exit 1; fi
grep -E "Assert failed|FAIL" negctl.log | head -3; echo "NEGCTL FAILED AS EXPECTED ($T)"
