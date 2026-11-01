#!/bin/sh
# Experiment 1: per-mutant survivor feedback (jump mutants first). Resumable; runs unattended.
cd /workspace/asic-competition
echo "- $(date '+%H:%M') CST exp1 START" >> logs/llm_progress.md
python3 tools/pcasm_llm_exp1.py --per-prog 6 "$@"
echo "- $(date '+%H:%M') CST exp1 END (exit $?) -> formal/pc_llm/exp1/summary.json" >> logs/llm_progress.md
