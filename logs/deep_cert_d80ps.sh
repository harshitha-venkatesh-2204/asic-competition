#!/bin/bash
# 2026-11-07: re-check d80 survivors with ALL facts (incl. llm_surv + llm_postset + hand + deterministic postset),
# STRICT attribution: llm_unique = killed by all facts but by NO non-LLM fact (scripted/trace/cfg/hand/postset).
# Golden control drops facts that ERROR/FAIL instead of aborting (fix for chk_spi_mode0 duplicate-id ERROR).
source /home/box/oss-cad-suite/environment 2>/dev/null
cd /workspace/asic-competition
echo "- $(date '+%Y-%m-%d %H:%M %Z') deep_cert d80ps (strict) START (only-surv d80, depth 80, all sources)" >> logs/llm_progress.md
python3 tools/deep_cert.py uart_tx uart_rx chk_uart chk_i2c chk_spi_mode0 i2c_master \
  --depth 80 --jobs 6 --tag d80ps --only-surv d80
rc=$?
echo "- $(date '+%Y-%m-%d %H:%M %Z') deep_cert d80ps (strict) END rc=$rc" >> logs/llm_progress.md
