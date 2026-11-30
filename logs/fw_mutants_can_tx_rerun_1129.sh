#!/bin/bash
# 2026-11-29: re-run the 50 can_tx.pe survivors of logs/fw_mutants_can_tx_rerun.log against the CAN TX tests
# including the new test_can_tx_clock_mismatch (filter 'test_can_tx' = ack_and_crc, arbitration, clock_mismatch)
unset CAN_TXMM_JSON CAN_TXMM_SWEEP CAN_MM_JSON CAN_MM_SWEEP CAN_TX_FW CAN_RX_FW COCOTB_TEST_FILTER   # a stray sweep env var invalidated the first launch
source /home/box/oss-cad-suite/environment 2>/dev/null
cd /workspace/asic-competition
date
RERUN_SURVIVORS=logs/fw_mutants_can_tx_rerun.log JOBS=5 COCOTB_TEST_FILTER='test_can_tx' python3 tools/fw_mutants.py firmware/can_tx.pe test_protocols CAN_TX_FW docs/fw_mutants_can_tx_rerun_1129.md > logs/fw_mutants_can_tx_rerun_1129.log 2>&1
echo DONE; date
