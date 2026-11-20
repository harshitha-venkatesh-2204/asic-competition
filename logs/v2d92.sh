#!/bin/bash
# 2026-11-19: strict recheck (depth 92, all facts incl isa + llm_multi, strict attribution, checkpointed, per-BMC timeout
# 6 h recorded as TIMEOUT instead of crashing) of the last 4 v2 survivors (chk_uart, EQUIV-BOUNDED). They execute at
# t=76-77 after the start edge (~cycle 80-82 from reset), just past depth 80; v2d120 died on a 7200 s timeout after 3/8.
source /home/box/oss-cad-suite/environment 2>/dev/null
cd /workspace/asic-competition; export PE_MUTSET=v2 DC_TIMEOUT=21600
L=logs/llm_progress.md
echo "- $(date '+%Y-%m-%d %H:%M %Z') v2d92 START (4 chk_uart EQUIV-BOUNDED survivors, depth 92, all facts incl isa+llm_multi, strict, checkpointed)" >> $L
python3 tools/deep_cert.py chk_uart --depth 92 --jobs 4 --tag v2d92 --only-ids formal/pc_deep/v2d92_ids.json >> logs/deep_cert_v2d92.log 2>&1
rc=$?
echo "- $(date '+%Y-%m-%d %H:%M %Z') v2d92 END rc=$rc" >> $L
