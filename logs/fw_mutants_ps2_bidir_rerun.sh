#!/bin/bash
# 2026-11-23: re-run the 26 survivors of the 171/197 baseline against the strengthened host model
# (100 us request-to-send gap, stop-bit framing error)
source /home/box/oss-cad-suite/environment
cd /workspace/ps2wt
date
RERUN_SURVIVORS=logs/fw_mutants_ps2_bidir.log JOBS=6 COCOTB_TEST_FILTER='test_ps2_host_to|test_ps2_bidir' python3 tools/fw_mutants.py firmware/ps2_device_bidir.pe test_protocols PS2B_FW docs/fw_mutants_ps2_bidir_rerun.md
echo DONE; date
