#!/bin/sh
# Exp2: bounded-equivalence triage of surviving mutants (miter). Runs unattended.
cd /workspace/asic-competition
echo "- $(date '+%H:%M') CST exp2 (mutant equivalence) START" >> logs/llm_progress.md
python3 -c "
import sys,json;sys.path.insert(0,'tools');import mutant_equiv as m
from pathlib import Path
w=m.assemble(Path('firmware/uart_tx.pe').read_text())
r=m.run(('uart_tx','_sanity_golden_vs_golden','sanity',w,list(w),60,20,900))
json.dump(r,open('formal/equiv_mut/sanity.json','w'),indent=1)"
EQ_JOBS=6 python3 tools/mutant_equiv.py --depth 60 --k 20 --timeout 900
echo "- $(date '+%H:%M') CST exp2 END -> formal/equiv_mut/results.json" >> logs/llm_progress.md
