#!/bin/bash
# 2026-12-07 (after dropping the end padding): negative controls for formal/fw_can_tx.sby (each mutated firmware must make the proof FAIL)
source /home/box/oss-cad-suite/environment 2>/dev/null
cd /workspace/asic-competition
echo "== NC1 (K3): after losing arbitration, keep transmitting (lostA: jmp bit [11] -> jmp txi)"
formal/negctl.sh can_tx cantx "s.replace('        jmp bit [11]          # T+16..27', '        jmp txi          # T+16..27')" 2>&1 | tail -3
echo "== NC2 (K2): one bit 1 tick short (mid: jmp chk [7] -> [6])"
formal/negctl.sh can_tx cantx "s.replace('mid:    jmp chk [7]', 'mid:    jmp chk [6]')" 2>&1 | tail -3
echo "== NC3 (K4): ACK slot not forced recessive (ackslot: set pin TXD 1 -> nop)"
formal/negctl.sh can_tx cantx "s.replace('ackslot: set pin TXD 1', 'ackslot: nop')" 2>&1 | tail -3
echo DONE
