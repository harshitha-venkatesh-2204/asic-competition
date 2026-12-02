#!/bin/bash
# 2026-12-01: after the can_tx.pe EOF-bit-7 fix (Y = 7 in the receive loop). Full can_tx mutation (all mutants,
# CAN TX tests), and the protocol suite on RTL and on the synth gate-level netlist. Stray env vars cleared first.
unset CAN_TXMM_JSON CAN_TXMM_SWEEP CAN_MM_JSON CAN_MM_SWEEP CAN_TX_FW CAN_RX_FW COCOTB_TEST_FILTER
source /home/box/oss-cad-suite/environment 2>/dev/null
cd /workspace/asic-competition
( date; cd test && SIM_BUILD=/tmp/dec01_rtl GATES=no TESTMOD=test_protocols python3 run_cocotb.py; date; echo DONE ) > logs/test_protocols_rtl_1201.log 2>&1 &
( date; cd test && SIM_BUILD=/tmp/dec01_gl GATES=yes PDK=ihp-sg13g2 PDK_ROOT=/home/box/pdk TESTMOD=test_protocols python3 run_cocotb.py; date; echo DONE ) > logs/test_protocols_gl_1201.log 2>&1 &
( date; JOBS=4 COCOTB_TEST_FILTER='test_can_tx' python3 tools/fw_mutants.py firmware/can_tx.pe test_protocols CAN_TX_FW docs/fw_mutants_can_tx_1201.md; echo DONE; date ) > logs/fw_mutants_can_tx_1201.log 2>&1 &
wait
