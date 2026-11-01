#!/bin/sh
# exp5: LLM + counterexample-trace context for distinguishable survivors not killed by exp3. Waits for exp3/exp4.
cd /workspace/asic-competition
while pgrep -f "trace_props.py|llm_exp4.sh" >/dev/null; do sleep 60; done
echo "- $(date +%H:%M) CST: exp5 START (trace_llm)" >> logs/llm_progress.md
python3 tools/trace_llm.py > logs/llm_exp5.log 2>&1
echo "- $(date +%H:%M) CST: exp5 END $(grep SUMMARY logs/llm_exp5.log | cut -c1-200)" >> logs/llm_progress.md
