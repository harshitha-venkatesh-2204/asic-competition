#!/bin/bash
# firmware mutation of can_tx.pe (both TX tests) and can_rx.pe (listen-only test), worktree /workspace/canwt @ 66a066a
source /home/box/oss-cad-suite/environment
cd /workspace/canwt
date
JOBS=4 COCOTB_TEST_FILTER='test_can_tx' python3 tools/fw_mutants.py firmware/can_tx.pe test_protocols CAN_TX_FW docs/fw_mutants_can_tx.md > logs/fw_mutants_can_tx.log 2>&1 &
JOBS=2 COCOTB_TEST_FILTER='test_can_rx' python3 tools/fw_mutants.py firmware/can_rx.pe test_protocols CAN_RX_FW docs/fw_mutants_can_rx.md > logs/fw_mutants_can_rx.log 2>&1 &
wait
echo DONE; date
