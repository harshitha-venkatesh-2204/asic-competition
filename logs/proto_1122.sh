#!/bin/bash
# test_protocols RTL + GL (synth netlist, as logs/suites.sh) on the PS/2 bidir branch
source /home/box/oss-cad-suite/environment 2>/dev/null
cd /workspace/ps2wt/test
L=../logs/suites_1122_proto.log; : > $L
for g in no yes; do
  GATES=$g PDK=ihp-sg13g2 PDK_ROOT=/home/box/pdk TESTMOD=test_protocols SIM_BUILD=sim_build_p$g RESULTS_XML=results_p$g.xml python3 run_cocotb.py > /tmp/p1122_$g.out 2>&1
  echo "GATES=$g test_protocols: $(grep -E 'TESTS=' /tmp/p1122_$g.out | tail -1)" >> $L
done
echo DONE >> $L
