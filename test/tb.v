`default_nettype none
`timescale 1ns / 1ps
// Testbench wrapper. uio pins are modelled as a wired-AND bus with pull-ups:
// a pin reads low if the chip drives it low (oe=1,out=0) or the external model pulls it low.
module tb ();
  initial begin
`ifdef VCD
    $dumpfile("waves.vcd");
`else
    $dumpfile("tb.fst");
`endif
    $dumpvars(0, tb);
    #1;
  end
  reg clk;
  reg rst_n;
  reg ena;
  reg [7:0] ui_in;
  reg [7:0] ext_val;          // external device drive, 1 = released/high
  wire [7:0] uo_out;
  wire [7:0] uio_out;
  wire [7:0] uio_oe;
`ifdef GL_TEST
  wire VPWR = 1'b1;
  wire VGND = 1'b0;
`endif
  wire [7:0] bus = ~(uio_oe & ~uio_out) & ext_val;
  wire [7:0] uio_in = bus;
  tt_um_harshitha_venkatesh_2204_protoemu user_project (
      .ui_in  (ui_in), .uo_out (uo_out), .uio_in (uio_in), .uio_out(uio_out),
      .uio_oe (uio_oe), .ena (ena), .clk (clk), .rst_n (rst_n)
`ifdef USE_POWER_PINS
      , .VPWR(VPWR), .VGND(VGND)
`endif
  );
endmodule
