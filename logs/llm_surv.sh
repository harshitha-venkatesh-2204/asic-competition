#!/bin/bash
# survivor-guided LLM proposer; waits for each program's d80 deep-cert result
cd /workspace/asic-competition; source /home/box/oss-cad-suite/environment
echo "- $(date '+%Y-%m-%d %H:%M %Z') START llm_surv (qwen2.5-coder-7b, survivors of d80)" >> logs/llm_progress.md
for p in uart_rx spi_mode0 chk_uart chk_i2c chk_spi_mode0 i2c_master; do
  while [ ! -f formal/pc_deep/d80/$p.json ]; do sleep 30; done
  python3 tools/llm_surv.py $p
done
echo "- $(date '+%Y-%m-%d %H:%M %Z') END llm_surv" >> logs/llm_progress.md
