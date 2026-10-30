# Requires iverilog, verilator, yosys on PATH (e.g. YosysHQ oss-cad-suite)
CFGS = 1000000:62500 50000000:115200 12000000:9600 1000000:250000
SRC = ref/uart_tx.v ref/uart_rx.v
.PHONY: test lint synth
test:
	@for c in $(CFGS); do f=$${c%%:*}; b=$${c##*:}; \
	 iverilog -g2012 -P tb_uart.CLK_HZ=$$f -P tb_uart.BAUD=$$b -o build_sim $(SRC) test/tb_uart.v && \
	 echo "CLK_HZ=$$f BAUD=$$b: $$(vvp -n build_sim | grep -E 'RESULT|FAIL' | tr '\n' ' ')"; done
lint:
	verilator --lint-only -Wall ref/uart_tx.v && verilator --lint-only -Wall ref/uart_rx.v
synth:
	for t in uart_tx uart_rx; do yosys -p "read_verilog src/$$t.v; synth -top $$t; stat" | grep -E '^ +[0-9]+ +cells'; done
