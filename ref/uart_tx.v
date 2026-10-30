`timescale 1ns/1ps
// UART transmitter, 8N1. Parameters: CLK_HZ, BAUD.
module uart_tx #(parameter CLK_HZ=50_000_000, parameter BAUD=115_200) (
  input  wire       clk, rst_n,
  input  wire       valid,      // pulse/hold with data when ready
  input  wire [7:0] data,
  output wire       ready,
  output reg        tx
);
  localparam integer DIV = CLK_HZ / BAUD;
  localparam integer W = (DIV > 1) ? $clog2(DIV) : 1;
  /* verilator lint_off WIDTHTRUNC */
  localparam [W-1:0] LAST = DIV-1;
  /* verilator lint_on WIDTHTRUNC */
  reg [W-1:0] cnt; reg [3:0] bitn; reg [9:0] sh; reg busy;
  assign ready = ~busy;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin tx<=1'b1; busy<=0; cnt<=0; bitn<=0; sh<=10'h3ff; end
    else if (!busy) begin
      if (valid) begin sh <= {1'b1, data, 1'b0}; busy<=1; cnt<=0; bitn<=0; tx<=1'b0; end
    end else if (cnt == LAST) begin
      cnt <= 0;
      if (bitn == 9) begin busy<=0; tx<=1'b1; end
      else begin bitn <= bitn+1; tx <= sh[bitn+1]; end
    end else cnt <= cnt+1;
endmodule
