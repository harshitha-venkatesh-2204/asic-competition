#!/bin/bash
# 2026-11-07: after d80ps, re-check its survivors at BMC depth 100 (a UART frame is ~78 cycles at clkdiv=0,
# so stop-bit checks at t=74..78 after the start edge are just beyond depth 80). Same facts, strict attribution.
source /home/box/oss-cad-suite/environment 2>/dev/null
cd /workspace/asic-competition
while pgrep -f "deep_cert.py .*--tag d80ps" >/dev/null; do sleep 30; done
echo "- $(date '+%Y-%m-%d %H:%M %Z') deep_cert d100 START (only-surv d80ps, depth 100, all sources, strict)" >> logs/llm_progress.md
python3 tools/deep_cert.py chk_uart uart_tx chk_spi_mode0 i2c_master --depth 100 --jobs 6 --tag d100 --only-surv d80ps
rc=$?
echo "- $(date '+%Y-%m-%d %H:%M %Z') deep_cert d100 END rc=$rc" >> logs/llm_progress.md
