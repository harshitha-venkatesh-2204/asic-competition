#!/bin/bash
cd /workspace/asic-competition
echo "- $(date +%H:%M) CST combined_cert START" >> logs/llm_progress.md
python3 tools/combined_cert.py uart_tx uart_rx spi_mode0 chk_uart chk_i2c chk_spi_mode0 i2c_master > logs/combined_cert.log 2>&1
echo "- $(date +%H:%M) CST combined_cert END rc=$? $(grep SUMMARY logs/combined_cert.log | cut -c1-200)" >> logs/llm_progress.md
