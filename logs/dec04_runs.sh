#!/bin/bash
# 2026-12-04: test-only change (test_can_tx_end_of_frame case 4 + exact byte count after a lost arbitration).
# Protocol suite on RTL and on the synth gate-level netlist; then a full can_tx mutation re-run (not a merge gate).
unset CAN_TXMM_JSON CAN_TXMM_SWEEP CAN_MM_JSON CAN_MM_SWEEP CAN_TX_FW CAN_RX_FW COCOTB_TEST_FILTER
source /home/box/oss-cad-suite/environment 2>/dev/null
cd /workspace/asic-competition
( date; cd test && SIM_BUILD=/tmp/dec04_rtl_full GATES=no TESTMOD=test_protocols RESULTS_XML=/tmp/dec04_rtl.xml python3 run_cocotb.py; date; echo DONE ) > logs/test_protocols_rtl_1204.log 2>&1 &
( date; cd test && SIM_BUILD=/tmp/dec04_gl GATES=yes PDK=ihp-sg13g2 PDK_ROOT=/home/box/pdk TESTMOD=test_protocols RESULTS_XML=/tmp/dec04_gl.xml python3 run_cocotb.py; date; echo DONE ) > logs/test_protocols_gl_1204.log 2>&1 &
wait
( date; JOBS=6 COCOTB_TEST_FILTER='test_can_tx' python3 tools/fw_mutants.py firmware/can_tx.pe test_protocols CAN_TX_FW docs/fw_mutants_can_tx_1204.md; echo DONE; date ) > logs/fw_mutants_can_tx_1204.log 2>&1
