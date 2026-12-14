#!/bin/bash
# Local Tiny Tapeout precheck (ihp-sg13cmos5l; KLayout 0.30.8 + magic from tt/precheck/default.nix).
# usage: tools/precheck_local.sh <hardened worktree>   (needs the one-time setup in tools/harden_local.sh,
#        plus a python venv $HARD/pcvenv with tt/precheck/requirements.txt)
P=$(realpath "$1")
HARD=${HARD:-/workspace/hardening}
. $HOME/.nix-profile/etc/profile.d/nix.sh
unset VERILATOR_ROOT YOSYSHQ_ROOT PYTHONPATH PYTHONHOME
export PDK_ROOT=$HARD/pdk PDK=ihp-sg13cmos5l
# The TT action puts the post-PnR netlist next to the GDS as <top>.v (tt_submission); precheck's
# Verilog syntax and power-pin checks read it from there. yowasp-yosys comes from the precheck venv.
G=$P/runs/wokwi/final; cp $G/pnl/tt_um_harshitha_venkatesh_2204_protoemu.pnl.v $G/gds/tt_um_harshitha_venkatesh_2204_protoemu.v
cd $HARD/tt/precheck
date
nix-shell default.nix --run "export PATH=$HARD/pcvenv/bin:\$PATH; $HARD/pcvenv/bin/python precheck.py --tech ihp-sg13cmos5l --gds $P/runs/wokwi/final/gds/tt_um_harshitha_venkatesh_2204_protoemu.gds"
echo "EXIT $?"; date
