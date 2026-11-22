#!/bin/bash
# Local Tiny Tapeout precheck (ihp-sg13cmos5l; KLayout 0.30.8 + magic from tt/precheck/default.nix).
# usage: tools/precheck_local.sh <hardened worktree>   (needs the one-time setup in tools/harden_local.sh,
#        plus a python venv $HARD/pcvenv with tt/precheck/requirements.txt)
P=$(realpath "$1")
HARD=${HARD:-/workspace/hardening}
. $HOME/.nix-profile/etc/profile.d/nix.sh
unset VERILATOR_ROOT YOSYSHQ_ROOT PYTHONPATH PYTHONHOME
export PDK_ROOT=$HARD/pdk PDK=ihp-sg13cmos5l
cd $HARD/tt/precheck
date
nix-shell default.nix --run "$HARD/pcvenv/bin/python precheck.py --tech ihp-sg13cmos5l --gds $P/runs/wokwi/final/gds/tt_um_hvenkatesh_protoemu.gds"
echo "EXIT $?"; date
