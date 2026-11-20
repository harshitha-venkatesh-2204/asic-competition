#!/bin/bash
# full RTL + GL cocotb suites; summary -> logs/suites_<date>.log
source /home/box/oss-cad-suite/environment 2>/dev/null
cd /workspace/asic-competition/test
L=../logs/suites_$(date +%m%d_%H%M).log
for g in no yes; do for m in test test_usb test_monitor test_demo test_protocols; do
  GATES=$g PDK=ihp-sg13g2 PDK_ROOT=/home/box/pdk TESTMOD=$m python3 run_cocotb.py > /tmp/suite_${g}_$m.out 2>&1
  echo "GATES=$g $m: $(grep -E 'TESTS=' /tmp/suite_${g}_$m.out | tail -1)" >> $L
done; done
echo DONE >> $L
