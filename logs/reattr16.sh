#!/bin/bash
# 2026-11-15: strict re-attribution of the 16 v2 LLM-unique kills with isa facts in the NON-LLM pool (depth 80).
source /home/box/oss-cad-suite/environment 2>/dev/null
cd /workspace/asic-competition; export PE_MUTSET=v2
L=logs/llm_progress.md
echo "- $(date '+%Y-%m-%d %H:%M %Z') reattr16 START (16 v2 LLM-unique kills, depth 80, all facts incl isa, strict)" >> $L
python3 tools/deep_cert.py uart_tx uart_rx spi_mode0 chk_uart chk_spi_mode0 chk_i2c --depth 80 --jobs 2 --tag v2reattr --only-ids formal/pc_deep/v2_llm_unique16.json > logs/deep_cert_v2reattr.log 2>&1
echo "- $(date '+%Y-%m-%d %H:%M %Z') reattr16 END rc=$?" >> $L
