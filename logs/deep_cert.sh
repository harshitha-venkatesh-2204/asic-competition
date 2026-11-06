#!/bin/bash
# deep combined certificate, depth 80 (tools/deep_cert.py); log logs/deep_cert_d80.log
source /home/box/oss-cad-suite/environment 2>/dev/null
cd /workspace/asic-competition
echo "$(date '+%F %H:%M %Z') deep_cert d80 START" >> logs/llm_progress.md
python3 tools/deep_cert.py uart_tx uart_rx spi_mode0 chk_uart chk_i2c chk_spi_mode0 i2c_master --depth 80 --jobs 6 --tag d80
echo "$(date '+%F %H:%M %Z') deep_cert d80 END rc=$?" >> logs/llm_progress.md
