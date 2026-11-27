#!/bin/bash
# negative controls for formal/fw_can_rx.sby (each mutated firmware must make the proof FAIL)
source /home/box/oss-cad-suite/environment 2>/dev/null
cd /workspace/asic-competition
echo "== NC1 (R1): drive TXD dominant at the end of every frame (listen-only broken)"
formal/negctl.sh can_rx canrx "s.replace('.pin RXD 1', '.pin RXD 1\n.pin TXD 0').replace('        push\n        jmp top', '        push\n        set oe TXD 1\n        jmp top')" 2>&1 | tail -3
echo "== NC2 (R2): first sample 1 tick early (set x 7 [10] -> [9])"
formal/negctl.sh can_rx canrx "s.replace('set x 7 [10]', 'set x 7 [9]')" 2>&1 | tail -3
echo "== NC3 (R2 gap): skip one bit after every byte (16 extra ticks: 32-tick gap, same phase)"
formal/negctl.sh can_rx canrx "s.replace('byte complete\n        set x 7\n', 'byte complete\n        set x 7\n        nop [15]\n')" 2>&1 | tail -3
echo "== NC3b (R2): 17-tick bits (wt: jmp bit [11] -> [12]); kept to show the tool-error case is now reported as INCONCLUSIVE, not FAIL"
formal/negctl.sh can_rx canrx "s.replace('wt:     jmp bit [11]', 'wt:     jmp bit [12]')" 2>&1 | tail -3
echo "== NC4 (R3): end of frame after 6 recessive bits (set y 6 -> set y 5)"
formal/negctl.sh can_rx canrx "s.replace('        set y 6 ', '        set y 5 ')" 2>&1 | tail -3
echo "== NC5 (R4): 9-bit bytes (set x 7 after push -> set x 8)"
formal/negctl.sh can_rx canrx "s.replace('byte complete\n        set x 7', 'byte complete\n        set x 8')" 2>&1 | tail -3
echo DONE
