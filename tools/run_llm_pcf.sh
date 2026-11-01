#!/bin/sh
# Reproduce the local-LLM Direction 3 run (see docs/pcasm_llm_results.md). LOCAL ONLY: llama-server binds 127.0.0.1.
set -e
cd "$(dirname "$0")/.."
M=${1:-/home/box/llm/qwen2.5-coder-7b-instruct-q4_k_m.gguf}
python3 tools/pcasm_llm_propose.py uart_tx uart_rx chk_uart i2c_master chk_i2c spi_mode0 chk_spi_mode0 \
  --model "$M" --samples 1 --temp 0.2 --max-props 20 --mutants
