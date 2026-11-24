#!/bin/bash
# test_protocols RTL + GL (synth netlist, as logs/suites.sh) on feat/nov22-ps2-host2dev after merging master 252f124
source /home/box/oss-cad-suite/environment 2>/dev/null
cd /workspace/ps2wt/test
L=../logs/suites_1123_proto.log; : > $L; date >> $L
for g in no yes; do
  GATES=$g PDK=ihp-sg13g2 PDK_ROOT=/home/box/pdk TESTMOD=test_protocols SIM_BUILD=/tmp/p1123_b$g RESULTS_XML=/tmp/p1123_$g.xml python3 run_cocotb.py > /tmp/p1123_$g.out 2>&1 &
done
wait
for g in no yes; do echo "GATES=$g test_protocols: $(grep -E 'TESTS=' /tmp/p1123_$g.out | tail -1)" >> $L; grep -E 'FAIL ' /tmp/p1123_$g.out >> $L; done
date >> $L; echo DONE >> $L
