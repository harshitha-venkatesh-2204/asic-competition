#!/bin/bash
# re-run the 59 can_tx.pe survivors of logs/fw_mutants_can_tx.log (tests @ 66a066a) against the tests @ 44fd87f (bit-8 loss case, post-stream byte)
source /home/box/oss-cad-suite/environment
cd /workspace/canwt
date
cp /workspace/asic-competition/logs/fw_mutants_can_tx.log /tmp/can_tx_first.log
RERUN_SURVIVORS=/tmp/can_tx_first.log JOBS=5 COCOTB_TEST_FILTER='test_can_tx' python3 tools/fw_mutants.py firmware/can_tx.pe test_protocols CAN_TX_FW docs/fw_mutants_can_tx_rerun.md > logs/fw_mutants_can_tx_rerun.log 2>&1
echo DONE; date
