#!/bin/bash
# 2026-11-17: relaunched with --jobs 3 after the box restarted (08:12 CST Nov 17) and the Nov 16 run died with 0 mutants checkpointed.
# 2026-11-16: re-run the v2d80i strict depth-80 recheck for i2c_master (the Nov 15-16 run ended at 11:49 CST
# without writing its json). deep_cert now checkpoints each mutant to formal/pc_deep/v2d80i/i2c_master.partial.jsonl.
source /home/box/oss-cad-suite/environment 2>/dev/null
cd /workspace/asic-competition; export PE_MUTSET=v2
L=logs/llm_progress.md
echo "- $(date '+%Y-%m-%d %H:%M %Z') i2cm_v2d80i START (i2c_master only-surv v2d80l, depth 80, all facts incl isa, strict, checkpointed)" >> $L
python3 tools/deep_cert.py i2c_master --depth 80 --jobs 3 --tag v2d80i --only-surv v2d80l >> logs/deep_cert_v2d80i_i2cm.log 2>&1
echo "- $(date '+%Y-%m-%d %H:%M %Z') i2cm_v2d80i END rc=$?" >> $L
