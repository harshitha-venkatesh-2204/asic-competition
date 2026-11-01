#!/bin/sh
# exp4: rerun the 20 UNKNOWN (timeout) equivalence cases at depth 30 / k 12 / timeout 1800, after exp3 finishes.
cd /workspace/asic-competition
while pgrep -f trace_props.py >/dev/null; do sleep 60; done
echo "- $(date +%H:%M) CST: exp4 START (timeout retry)" >> logs/llm_progress.md
EQ_RETRY=1 EQ_JOBS=6 python3 tools/mutant_equiv.py --depth 30 --k 12 --timeout 1800 > logs/llm_exp4.log 2>&1
echo "- $(date +%H:%M) CST: exp4 END $(grep COUNTS logs/llm_exp4.log)" >> logs/llm_progress.md
