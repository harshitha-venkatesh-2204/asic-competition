#!/bin/bash
# firmware mutation runs for the 2026-11-20 night: SWD then JTAG (RTL, against the far-end models)
source /home/box/oss-cad-suite/environment
cd /workspace/asic-competition
JOBS=4 COCOTB_TEST_FILTER=test_swd python3 tools/fw_mutants.py firmware/swd.pe test_protocols SWD_FW docs/fw_mutants_swd.md > logs/fw_mutants_swd.log 2>&1
JOBS=4 COCOTB_TEST_FILTER=test_jtag python3 tools/fw_mutants.py firmware/jtag.pe test_protocols JTAG_FW docs/fw_mutants_jtag.md > logs/fw_mutants_jtag.log 2>&1
echo DONE >> logs/fw_mutants_jtag.log
