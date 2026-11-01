#!/bin/sh
cd /workspace/asic-competition
while ! { grep -q COUNTS logs/llm_exp2.log && [ -f formal/equiv_mut/results.json ]; }; do sleep 30; done
python3 tools/mutant_equiv_report.py > logs/llm_exp2_report.out 2>&1
echo "- $(date '+%H:%M') CST: exp2 DONE; MUTANT_EQUIV.md regenerated (finisher)" >> logs/llm_progress.md
