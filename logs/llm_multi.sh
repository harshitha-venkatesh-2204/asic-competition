#!/bin/bash
# 2026-11-18: multi-instruction / frame LLM facts aimed at v2 survivors missed by ALL scripted + isa facts (tools/llm_multi.py).
source /home/box/oss-cad-suite/environment 2>/dev/null
cd /workspace/asic-competition; export PE_MUTSET=v2
L=logs/llm_progress.md
echo "- $(date '+%Y-%m-%d %H:%M %Z') llm_multi START (i2c_master uart_rx chk_uart uart_tx chk_i2c; v2 survivors from v2_final.json)" >> $L
for p in i2c_master uart_rx chk_uart uart_tx chk_i2c; do
  python3 tools/llm_multi.py $p >> logs/llm_multi.log 2>&1
  echo "- $(date '+%Y-%m-%d %H:%M %Z') llm_multi $p done: $(grep "^$p {" logs/llm_multi.log | tail -1)" >> $L
done
echo "- $(date '+%Y-%m-%d %H:%M %Z') llm_multi END" >> $L
