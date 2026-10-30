#!/usr/bin/env bash
# Same as `make lint test`, for machines without make.
set -e
verilator --lint-only -Wall ref/uart_tx.v && verilator --lint-only -Wall ref/uart_rx.v && echo "lint: clean"
fail=0
for c in 1000000:62500 50000000:115200 12000000:9600 1000000:250000; do
  f=${c%%:*}; b=${c##*:}
  iverilog -g2012 -P tb_uart.CLK_HZ=$f -P tb_uart.BAUD=$b -o build_sim ref/uart_tx.v ref/uart_rx.v test/tb_uart.v
  out=$(vvp -n build_sim | grep -E 'RESULT|FAIL|PASS' | tr '\n' ' ')
  echo "CLK_HZ=$f BAUD=$b: $out"; [[ $out == *PASS* ]] || fail=1
done
exit $fail
