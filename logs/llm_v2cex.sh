#!/bin/bash
# 2026-11-13: LLM proposer on DISTINGUISHABLE v2 survivors (after v2d80l) WITH the golden-vs-mutant miter
# counterexample trace from formal/equiv_mut_v2 (llm_v2 never saw v2 traces: they did not exist yet).
# Then strict depth-80 recheck of v2d80l survivors (all facts incl llm_v2cex), small programs first.
source /home/box/oss-cad-suite/environment 2>/dev/null
cd /workspace/asic-competition; export PE_MUTSET=v2
L=logs/llm_progress.md; P="spi_mode0 uart_tx chk_uart chk_i2c chk_spi_mode0"
echo "- $(date '+%Y-%m-%d %H:%M %Z') llm_v2cex START (DISTINGUISHABLE v2 survivors + miter cex traces; $P)" >> $L
for p in $P; do python3 tools/llm_surv.py --tag v2d80l --src llm_v2cex --samples 2 --eqdir equiv_mut_v2 --only-cls DISTINGUISHABLE $p
  echo "- $(date '+%Y-%m-%d %H:%M %Z') llm_v2cex $p done: $(grep "^$p {" logs/llm_v2cex.log | tail -1 | cut -c1-160)" >> $L; done > logs/llm_v2cex.log 2>&1
echo "- $(date '+%Y-%m-%d %H:%M %Z') llm_v2cex END; v2d80c START (only-surv v2d80l, depth 80, all facts, strict; $P)" >> $L
python3 tools/deep_cert.py $P --depth 80 --jobs 6 --tag v2d80c --only-surv v2d80l > logs/deep_cert_v2d80c.log 2>&1
echo "- $(date '+%Y-%m-%d %H:%M %Z') v2d80c END rc=$?" >> $L
