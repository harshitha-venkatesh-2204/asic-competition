#!/bin/bash
# 2026-11-18: deeper strict recheck (depth 120, all facts incl isa, strict attribution) of the 14 EQUIV-BOUNDED
# v2 survivors outside i2c_master. Their mutated pcs execute late in a frame (~t=76-80 at clkdiv 0), at or past depth 80.
source /home/box/oss-cad-suite/environment 2>/dev/null
cd /workspace/asic-competition; export PE_MUTSET=v2
L=logs/llm_progress.md
echo "- $(date '+%Y-%m-%d %H:%M %Z') v2d120 START (14 EQUIV-BOUNDED survivors, depth 120, all facts incl isa, strict, checkpointed)" >> $L
python3 tools/deep_cert.py uart_tx uart_rx chk_i2c chk_uart --depth 120 --jobs 4 --tag v2d120 --only-ids formal/pc_deep/v2d120_ids.json >> logs/deep_cert_v2d120.log 2>&1
echo "- $(date '+%Y-%m-%d %H:%M %Z') v2d120 END rc=$?" >> $L
