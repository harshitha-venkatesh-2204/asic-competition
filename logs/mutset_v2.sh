#!/bin/bash
# 2026-11-10: held-out mutant set v2 (PE_MUTSET=v2, new operators). Protocol: measure kills with the EXISTING
# fact pool (none tuned to v2), then LLM proposes on v2 survivors BEFORE any new non-LLM facts, then strict recheck.
source /home/box/oss-cad-suite/environment 2>/dev/null
cd /workspace/asic-competition; export PE_MUTSET=v2
L=logs/llm_progress.md; P="uart_tx uart_rx spi_mode0 chk_uart chk_i2c chk_spi_mode0 i2c_master"
echo "- $(date '+%Y-%m-%d %H:%M %Z') v2d40 START (deep_cert v2 mutants, depth 40, existing facts)" >> $L
python3 tools/deep_cert.py $P --depth 40 --jobs 7 --tag v2d40 > logs/deep_cert_v2d40.log 2>&1
echo "- $(date '+%Y-%m-%d %H:%M %Z') v2d40 END rc=$?; llm_v2 START" >> $L
for p in $P; do python3 tools/llm_surv.py --tag v2d40 --src llm_v2 --samples 2 $p; done > logs/llm_v2.log 2>&1
echo "- $(date '+%Y-%m-%d %H:%M %Z') llm_v2 END rc=$?; v2d80l START (only-surv v2d40, depth 80, all facts incl llm_v2, strict)" >> $L
python3 tools/deep_cert.py $P --depth 80 --jobs 7 --tag v2d80l --only-surv v2d40 > logs/deep_cert_v2d80l.log 2>&1
echo "- $(date '+%Y-%m-%d %H:%M %Z') v2d80l END rc=$?" >> $L
