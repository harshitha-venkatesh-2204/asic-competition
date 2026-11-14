#!/bin/bash
# 2026-11-12: classify v2 survivors (after v2d80l) with the observable-output miter (BMC 40, k-ind 20).
source /home/box/oss-cad-suite/environment 2>/dev/null
cd /workspace/asic-competition; export PE_MUTSET=v2
L=logs/llm_progress.md
echo "- $(date '+%Y-%m-%d %H:%M %Z') equiv_v2 START (6 progs, miter BMC 40 / k-ind 20, timeout 900 s)" >> $L
EQ_JOBS=4 python3 tools/mutant_equiv_v2.py --depth 40 --k 20 --timeout 900 uart_tx uart_rx spi_mode0 chk_uart chk_i2c chk_spi_mode0 > logs/equiv_v2.log 2>&1
echo "- $(date '+%Y-%m-%d %H:%M %Z') equiv_v2 END rc=$?; waiting for v2d80l" >> $L
while pgrep -f "tag v2d80l" >/dev/null; do sleep 60; done
EQ_JOBS=6 python3 tools/mutant_equiv_v2.py --depth 40 --k 20 --timeout 900 i2c_master > logs/equiv_v2_i2c_master.log 2>&1
echo "- $(date '+%Y-%m-%d %H:%M %Z') equiv_v2 i2c_master END rc=$?" >> $L
