#!/bin/bash
# test_protocols RTL + GL (synth netlist test/gate_level_netlist.v) on feat/nov29-can-tx-clock-mismatch (test-only change)
source /home/box/oss-cad-suite/environment 2>/dev/null
unset CAN_TXMM_JSON CAN_TXMM_SWEEP CAN_MM_JSON CAN_MM_SWEEP CAN_TX_FW CAN_RX_FW COCOTB_TEST_FILTER   # a stray sweep env var invalidated the first launch
cd /workspace/asic-competition/test
for g in no yes; do
  n=$([ $g = no ] && echo rtl || echo gl); L=/workspace/asic-competition/logs/test_protocols_${n}_1129.log
  ( date > $L; GATES=$g PDK=ihp-sg13g2 PDK_ROOT=/home/box/pdk TESTMOD=test_protocols SIM_BUILD=/tmp/p1129_b$g RESULTS_XML=/tmp/p1129_$g.xml python3 run_cocotb.py >> $L 2>&1; date >> $L; echo DONE >> $L ) &
done
wait
