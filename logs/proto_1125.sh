#!/bin/bash
# test_protocols RTL + GL (synth netlist test/gate_level_netlist.v, as logs/suites.sh) on feat/nov25-can-tx 66a066a (worktree /workspace/canwt)
source /home/box/oss-cad-suite/environment 2>/dev/null
cd /workspace/canwt/test
L=/workspace/canwt/logs/suites_1125_proto.log; : > $L; date >> $L
for g in no yes; do
  GATES=$g PDK=ihp-sg13g2 PDK_ROOT=/home/box/pdk TESTMOD=test_protocols SIM_BUILD=/tmp/p1125_b$g RESULTS_XML=/tmp/p1125_$g.xml python3 run_cocotb.py > /tmp/p1125_$g.out 2>&1 &
done
wait
for g in no yes; do echo "GATES=$g test_protocols: $(grep -E 'TESTS=' /tmp/p1125_$g.out | tail -1)" >> $L; grep -E 'FAIL ' /tmp/p1125_$g.out >> $L; grep -E 'CAN ' /tmp/p1125_$g.out | sed "s/^/GATES=$g /" >> $L; done
date >> $L; echo DONE >> $L
