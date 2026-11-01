#!/bin/sh
# exp3: trace-guided properties for DISTINGUISHABLE survivors (resumable per program)
cd /workspace/asic-competition
echo "- $(date +%H:%M) CST: exp3 START (tools/trace_props.py)" >> logs/llm_progress.md
python3 tools/trace_props.py > logs/llm_exp3.log 2>&1
echo "- $(date +%H:%M) CST: exp3 END rc=$? $(grep SUMMARY logs/llm_exp3.log | cut -c1-200)" >> logs/llm_progress.md
