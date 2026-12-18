// Abstraction for formal/wdt.sby: the engine core and USB device are replaced by modules whose
// outputs are unconstrained every clock (anyseq). This over-approximates every behaviour of the
// real blocks (any pc / wait_stall sequence), so a watchdog property proven here holds for the RTL.
module pe_core #(parameter AW = 6) (
  input  wire        clk, rst_n, run, soft_rst,
  input  wire [15:0] clkdiv,
  input  wire        imem_we, input wire [AW-1:0] imem_waddr, input wire [15:0] imem_wdata,
  input  wire [AW-1:0] imem_raddr, output wire [15:0] imem_rdata,
  input  wire        tx_we,  input wire [7:0] tx_wdata, output wire tx_full, output wire tx_empty,
  input  wire        rx_re,  output wire [7:0] rx_rdata, output wire rx_empty, output wire rx_full,
  input  wire [7:0]  pins_in,
  output wire [7:0]  pins_out, output wire [7:0] pins_oe,
  output wire        flag, output wire halted,
  output wire [AW-1:0] pc,
  input  wire        viol_clr, input wire [15:0] seed,
  output wire        viol_valid, output wire [5:0] viol_code, output wire [AW-1:0] viol_pc,
  output wire [15:0] viol_ts, output wire [7:0] viol_cnt, output wire [15:0] fz_cnt,
  output wire        wait_stall
);
  (* anyseq *) reg [46+AW:0] a_v;
  assign {viol_valid, viol_code, viol_pc, viol_ts, viol_cnt, fz_cnt} = a_v;
  (* anyseq *) reg [15:0] a_rd; (* anyseq *) reg [7:0] a_rx, a_po, a_poe; (* anyseq *) reg [AW-1:0] a_pc;
  (* anyseq *) reg [6:0] a_b;
  assign imem_rdata = a_rd; assign rx_rdata = a_rx; assign pins_out = a_po; assign pins_oe = a_poe;
  assign pc = a_pc; assign {tx_full, tx_empty, rx_empty, rx_full, flag, halted, wait_stall} = a_b;
endmodule

module usb_dev (
  input  wire clk, input wire rst_n, input wire en, input wire ls, input wire dp_i, input wire dm_i,
  output wire dp_o, output wire dm_o, output wire d_oe, output wire pu_o,
  output wire [6:0] addr, output wire configured, output wire [7:0] last_req, output wire [7:0] pkts
);
  (* anyseq *) reg [3:0] a_l; (* anyseq *) reg [6:0] a_a; (* anyseq *) reg a_c; (* anyseq *) reg [7:0] a_r, a_p;
  assign {dp_o, dm_o, d_oe, pu_o} = a_l; assign addr = a_a; assign configured = a_c;
  assign last_req = a_r; assign pkts = a_p;
endmodule
