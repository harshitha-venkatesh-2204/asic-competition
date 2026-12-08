#!/bin/bash
# 2026-12-07: firmware change, can_tx.pe drops the 3-word end padding (59 -> 56 words; no RTL change).
# Gate: can_tx proof + cover, the 3 negative controls, protocol suite on RTL and on the synth gate-level netlist.
# Then a full can_tx mutation re-run (not a merge gate; runs after the gate jobs).
unset CAN_TXMM_JSON CAN_TXMM_SWEEP CAN_MM_JSON CAN_MM_SWEEP CAN_TX_FW CAN_RX_FW COCOTB_TEST_FILTER
source /home/box/oss-cad-suite/environment 2>/dev/null
cd /workspace/asic-competition
python3 tools/fw2hex.py && python3 tools/fwinv.py formal/fw/can_tx.hex exact cantx
( date; cd test && SIM_BUILD=/tmp/dec07_rtl GATES=no TESTMOD=test_protocols RESULTS_XML=/tmp/dec07_rtl.xml python3 run_cocotb.py; date; echo DONE ) > logs/test_protocols_rtl_1207.log 2>&1 &
( date; cd test && SIM_BUILD=/tmp/dec07_gl GATES=yes PDK=ihp-sg13g2 PDK_ROOT=/home/box/pdk TESTMOD=test_protocols RESULTS_XML=/tmp/dec07_gl.xml python3 run_cocotb.py; date; echo DONE ) > logs/test_protocols_gl_1207.log 2>&1 &
( date; cd formal && time sby -f fw_can_tx.sby prove; date ) > logs/fw_can_tx_prove_1207.log 2>&1 &
( date; cd formal && time sby -f fw_can_tx.sby cover; date ) > logs/fw_can_tx_cover_1207.log 2>&1 &
( sed -e 's/2026-12-01 (after the EOF-bit-7 fix)/2026-12-07 (after dropping the end padding)/' logs/negctl_can_1201.sh > logs/negctl_can_1207.sh; bash logs/negctl_can_1207.sh ) > logs/negctl_can_1207.log 2>&1 &
wait
echo GATE_DONE > logs/dec07_gate.done
( date; JOBS=6 COCOTB_TEST_FILTER='test_can_tx' python3 tools/fw_mutants.py firmware/can_tx.pe test_protocols CAN_TX_FW docs/fw_mutants_can_tx_1207.md; echo DONE; date ) > logs/fw_mutants_can_tx_1207.log 2>&1
