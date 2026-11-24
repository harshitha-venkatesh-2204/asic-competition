#!/bin/bash
# firmware mutation of ps2_device_bidir.pe against all bidir tests (host->device, conversation, device->host scancodes, inhibit)
source /home/box/oss-cad-suite/environment
cd /workspace/ps2wt
date
JOBS=4 COCOTB_TEST_FILTER='test_ps2_host_to|test_ps2_bidir' python3 tools/fw_mutants.py firmware/ps2_device_bidir.pe test_protocols PS2B_FW docs/fw_mutants_ps2_bidir.md
echo DONE; date
