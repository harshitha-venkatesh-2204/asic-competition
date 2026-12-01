#!/bin/bash
# 2026-11-30: re-run the 29 can_tx.pe survivors of logs/fw_mutants_can_tx_rerun_1129.log against the CAN TX tests
# including the new test_can_tx_end_of_frame (filter 'test_can_tx' = ack_and_crc, arbitration, clock_mismatch, end_of_frame)
unset CAN_TXMM_JSON CAN_TXMM_SWEEP CAN_MM_JSON CAN_MM_SWEEP CAN_TX_FW CAN_RX_FW COCOTB_TEST_FILTER   # stray env vars invalidated a run before
source /home/box/oss-cad-suite/environment 2>/dev/null
cd /workspace/asic-competition
date
RERUN_SURVIVORS=logs/fw_mutants_can_tx_rerun_1129.log JOBS=5 COCOTB_TEST_FILTER='test_can_tx' python3 tools/fw_mutants.py firmware/can_tx.pe test_protocols CAN_TX_FW docs/fw_mutants_can_tx_rerun_1130.md > logs/fw_mutants_can_tx_rerun_1130.log 2>&1
echo DONE; date
