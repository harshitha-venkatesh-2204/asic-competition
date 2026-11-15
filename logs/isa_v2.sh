#!/bin/bash
# 2026-11-14: ISA-semantics facts (tools/isa_mine.py, NON-LLM template, src=isa) proved on golden, then
# strict depth-80 recheck of the 103 v2 survivors (only-surv v2d80l) with ALL facts. Small programs first.
source /home/box/oss-cad-suite/environment 2>/dev/null
cd /workspace/asic-competition; export PE_MUTSET=v2
L=logs/llm_progress.md; P="spi_mode0 uart_tx uart_rx chk_uart chk_i2c chk_spi_mode0 i2c_master"
echo "- $(date '+%Y-%m-%d %H:%M %Z') isa_mine START ($P)" >> $L
python3 tools/isa_mine.py $P > logs/isa_mine.log 2>&1
echo "- $(date '+%Y-%m-%d %H:%M %Z') isa_mine END rc=$?: $(tr '\n' ' ' < logs/isa_mine.log | cut -c1-400)" >> $L
echo "- $(date '+%Y-%m-%d %H:%M %Z') v2d80i START (only-surv v2d80l, depth 80, all facts incl isa, strict)" >> $L
python3 tools/deep_cert.py $P --depth 80 --jobs 6 --tag v2d80i --only-surv v2d80l > logs/deep_cert_v2d80i.log 2>&1
echo "- $(date '+%Y-%m-%d %H:%M %Z') v2d80i END rc=$?" >> $L
