#!/bin/sh
# Local yosys+ABC synthesis to IHP sg13g2 (typ lib) -> synth/stat.txt + test/gate_level_netlist.v
# Then: cd test && GATES=yes PDK=ihp-sg13g2 PDK_ROOT=/home/box/pdk python run_cocotb.py
set -e; cd "$(dirname "$0")/.."; yosys -q -l synth/yosys.log synth/synth.ys; grep -E "Chip area|cells$" synth/stat.txt | head
