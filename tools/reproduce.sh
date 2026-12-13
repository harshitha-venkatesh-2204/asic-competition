#!/usr/bin/env bash
# One command to re-run the main checks. Needs the OSS CAD Suite (cocotb 2, Icarus Verilog, SymbiYosys).
#   tools/reproduce.sh          simulation suites + one proof (about an hour on a laptop)
#   QUICK=1 tools/reproduce.sh  protocol suite only
set -u
cd "$(dirname "$0")/.."
fail=0
run() { echo "== $1"; shift; if "$@" > "logs/reproduce_$(date +%m%d)_$1.log" 2>&1; then echo "   pass"; else echo "   FAIL (see logs/)"; fail=1; fi; }
suite() { local name=$1; shift; (cd test && env "$@" SIM_BUILD=sim_build/repro_$name python3 run_cocotb.py) > logs/reproduce_$name.log 2>&1
  grep -E "TESTS=" logs/reproduce_$name.log | tail -1; grep -q "FAIL=0" logs/reproduce_$name.log || fail=1; }
echo "== assemble every firmware"
for f in firmware/*.pe; do python3 tools/peasm.py "$f" > /dev/null || { echo "   $f FAILED"; fail=1; }; done
echo "== protocol suite (firmware added after the hardware froze)"; suite protocols TESTMOD=test_protocols
if [ -z "${QUICK:-}" ]; then
  echo "== engine";  suite engine TESTMOD=test
  echo "== USB";     suite usb TESTMOD=test_usb
  echo "== monitor"; suite monitor TESTMOD=test_monitor
  echo "== CAN transmitter proof"
  (cd formal && sby -f fw_can_tx.sby prove > ../logs/reproduce_fw_can_tx.log 2>&1) && echo "   PASS" || { echo "   FAIL"; fail=1; }
fi
[ $fail = 0 ] && echo "ALL PASS" || echo "SOMETHING FAILED"
exit $fail
