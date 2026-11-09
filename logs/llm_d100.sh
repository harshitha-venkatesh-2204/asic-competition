#!/bin/bash
# 2026-11-08: survivor-guided LLM proposer on the last d100 survivor (chk_spi_mode0 pc35_jmp+1), then strict recheck @100
source /home/box/oss-cad-suite/environment 2>/dev/null
cd /workspace/asic-competition
echo "- $(date '+%Y-%m-%d %H:%M %Z') llm_d100 START (llm_surv --tag d100 --src llm_d100 --samples 4 chk_spi_mode0)" >> logs/llm_progress.md
python3 tools/llm_surv.py --tag d100 --src llm_d100 --samples 4 chk_spi_mode0
echo "- $(date '+%Y-%m-%d %H:%M %Z') llm_d100 END rc=$?; deep_cert d100l START" >> logs/llm_progress.md
python3 tools/deep_cert.py chk_spi_mode0 --depth 100 --jobs 6 --tag d100l --only-surv d100
echo "- $(date '+%Y-%m-%d %H:%M %Z') deep_cert d100l END rc=$?" >> logs/llm_progress.md
