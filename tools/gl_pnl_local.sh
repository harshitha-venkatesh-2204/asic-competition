#!/bin/bash
# Post-PnR gate-level simulation of a locally hardened netlist, all cocotb suites.
# usage: tools/gl_pnl_local.sh <repo checkout> <hardened worktree> <label>
#   copies <hardened worktree>/runs/wokwi/final/pnl/*.pnl.v to <repo checkout>/test/gate_level_netlist.v
#   (use a separate checkout, e.g. a git worktree, so the synth netlist in your main tree is untouched)
#   summary -> $HARD/gl_<label>.log, per-module output -> $HARD/gl_<label>_<module>.out
HARD=${HARD:-/workspace/hardening}
R=$(realpath "$1"); W=$(realpath "$2"); LBL=$3
source $HOME/oss-cad-suite/environment 2>/dev/null
cp $W/runs/wokwi/final/pnl/tt_um_harshitha_venkatesh_2204_protoemu.pnl.v $R/test/gate_level_netlist.v
cd $R/test
L=$HARD/gl_$LBL.log; : > $L
for m in test test_usb test_monitor test_demo test_protocols; do
  POWER_PINS=yes GATES=yes PDK=ihp-sg13cmos5l PDK_ROOT=$HARD/pdk SIM_BUILD=$R/test/sim_build/gl_$LBL \
    TESTMOD=$m RESULTS_XML=$HARD/gl_${LBL}_$m.xml python3 run_cocotb.py > $HARD/gl_${LBL}_$m.out 2>&1
  echo "PNL($LBL) $m: $(grep -E 'TESTS=' $HARD/gl_${LBL}_$m.out | tail -1)" >> $L
done
echo DONE >> $L
