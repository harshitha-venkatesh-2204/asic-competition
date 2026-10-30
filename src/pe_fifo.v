/*
 * Copyright (c) 2026 Harshitha Venkatesh
 * SPDX-License-Identifier: Apache-2.0
 */
`default_nettype none
// Small synchronous FIFO (depth 2**AW), first-word-fall-through.
module pe_fifo #(parameter AW = 2) (
  input  wire       clk, rst_n, clr,
  input  wire       we, input wire [7:0] wdata,
  input  wire       re, output wire [7:0] rdata,
  output wire       empty, full
);
  reg [7:0] mem [0:(1<<AW)-1];
  reg [AW:0] wp, rp;
  assign empty = (wp == rp);
  assign full  = (wp[AW] != rp[AW]) && (wp[AW-1:0] == rp[AW-1:0]);
  assign rdata = mem[rp[AW-1:0]];
  always @(posedge clk) if (we && !full) mem[wp[AW-1:0]] <= wdata;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin wp <= 0; rp <= 0; end
    else if (clr) begin wp <= 0; rp <= 0; end
    else begin
      if (we && !full) wp <= wp + 1'b1;
      if (re && !empty) rp <= rp + 1'b1;
    end
endmodule
