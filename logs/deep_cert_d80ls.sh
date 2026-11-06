#!/bin/bash
# re-check d80 survivors with llm_surv (+hand) facts included; authoritative llm_unique
source /home/box/oss-cad-suite/environment 2>/dev/null
cd /workspace/asic-competition
echo "- $(date '+%Y-%m-%d %H:%M %Z') deep_cert d80ls START (only-surv d80, depth 80)" >> logs/llm_progress.md
# programs that had survivors at d80
python3 tools/deep_cert.py uart_tx uart_rx chk_uart chk_i2c chk_spi_mode0 i2c_master --depth 80 --jobs 6 --tag d80ls --only-surv d80
echo "- $(date '+%Y-%m-%d %H:%M %Z') deep_cert d80ls END rc=$?" >> logs/llm_progress.md
