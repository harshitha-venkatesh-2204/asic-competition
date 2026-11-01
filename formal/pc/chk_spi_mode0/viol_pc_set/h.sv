`default_nettype none
`define FW_FREE_VIOL
module pc_h (input wire clk, rst_n, run, soft_rst, input wire [15:0] clkdiv,
  input wire tx_we, input wire [7:0] tx_wdata, input wire rx_re, input wire [7:0] pins_in,
  input wire viol_clr, input wire [15:0] seed);
`include "fw_common.vh"
  always @(*) assume (run && clkdiv == 0);
`include "prog_inv.vh"
`include "ref_inv.vh"
  always @(*) if (rst_n) begin
    assert (f_inv);
    P_viol_pc_set: assert (!viol_valid || (viol_pc == 2 || viol_pc == 18 || viol_pc == 25 || viol_pc == 36 || viol_pc == 37 || viol_pc == 39));
  end
endmodule
