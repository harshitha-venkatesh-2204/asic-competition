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

`ifdef FORMAL
  // ---- formal properties (SymbiYosys, see formal/fifo.sby)
  reg f_past_valid = 1'b0;
  always @(posedge clk) f_past_valid <= 1'b1;
  initial assume (!rst_n);
  wire [AW:0] f_cnt = wp - rp;
  always @(*) begin
    assert (f_cnt <= (1 << AW));                 // occupancy never exceeds depth
    assert (empty == (f_cnt == 0));
    assert (full  == (f_cnt == (1 << AW)));
  end
  // track one arbitrary element through the FIFO: it must come out unchanged and in order
  (* anyseq *) wire f_pick;
  reg f_trk = 1'b0; reg [7:0] f_val; reg [AW:0] f_ptr;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) f_trk <= 1'b0;
    else if (clr) f_trk <= 1'b0;
    else if (!f_trk && f_pick && we && !full) begin f_trk <= 1'b1; f_val <= wdata; f_ptr <= wp; end
    else if (f_trk && re && !empty && rp == f_ptr) f_trk <= 1'b0;
  wire [AW:0] f_dist = f_ptr - rp;
  always @(*) if (f_trk) begin
    assert (f_dist < f_cnt);                     // still inside the occupied window
    assert (mem[f_ptr[AW-1:0]] == f_val);        // not overwritten while queued
    if (rp == f_ptr) assert (rdata == f_val);    // comes out unchanged, in FIFO order
  end
  always @(posedge clk) if (f_past_valid && rst_n && $past(rst_n) && !$past(clr)) begin
    if ($past(full) && $past(we) && !$past(re)) assert ($stable(wp));   // overflow is dropped
    if ($past(empty) && $past(re)) assert ($stable(rp));                // underflow is ignored
  end
`ifndef FW_HEX   // stand-alone FIFO proof only (a write-only firmware never fills its RX FIFO)
  always @(posedge clk) begin
    cover (full);
    cover (f_trk && re && !empty && rp == f_ptr);
  end
`endif
`endif
endmodule
