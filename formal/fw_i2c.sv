// Firmware-level protocol properties for firmware/i2c_master.pe running on pe_core.
// Environment is fully free: the host may push any command bytes at any time, the
// bus (pins_in) may do anything, run/soft_rst/clkdiv may change at any time.
`default_nettype none
`include "i2c_master_labels.vh"
module fw_i2c (
  input wire clk, rst_n, run, soft_rst, input wire [15:0] clkdiv,
  input wire tx_we, input wire [7:0] tx_wdata, input wire rx_re, input wire [7:0] pins_in
);
  wire [7:0] pout, poe, rxd; wire [5:0] pc; wire txf, txe, rxe, rxf, flag, halted; wire [15:0] rd;
  pe_core #(.AW(6)) core (.clk(clk), .rst_n(rst_n), .run(run), .soft_rst(soft_rst), .clkdiv(clkdiv),
    .imem_we(1'b0), .imem_waddr(6'd0), .imem_wdata(16'd0), .imem_raddr(pc), .imem_rdata(rd),
    .tx_we(tx_we), .tx_wdata(tx_wdata), .tx_full(txf), .tx_empty(txe),
    .rx_re(rx_re), .rx_rdata(rxd), .rx_empty(rxe), .rx_full(rxf),
    .pins_in(pins_in), .pins_out(pout), .pins_oe(poe), .flag(flag), .halted(halted), .pc(pc));
  wire scl_hold = poe[6], sda_hold = poe[7];   // 1 = master pulls the line low
  reg fv = 0, fr = 0;
  always @(posedge clk) begin fv <= 1; fr <= rst_n; end
  // I1 open drain: the master never drives SCL/SDA high and never touches other pins
  always @(*) begin
    assert (pout == 8'h00);
    assert (poe[5:0] == 6'h00);
    assert (!halted);                         // the interpreter never reaches HALT padding
  end
  // I2 SDA may only change while the master itself holds SCL low, except for the
  // two intended edges with SCL released: the START fall and the STOP rise (and the
  // harmless SDA release at the top of START used for a repeated START).
  always @(posedge clk) if (fv && fr && rst_n && !$past(soft_rst) && $changed(sda_hold) && !$past(scl_hold))
    assert (($past(pc) == `FW_START + 3 && sda_hold)  ||   // START: SDA falls, SCL high
            ($past(pc) == `FW_STOP + 3  && !sda_hold) ||   // STOP:  SDA rises, SCL high
            ($past(pc) == `FW_START     && !sda_hold));    // release before repeated START
  // I3 the master only releases SCL from a state where SDA is stable for the high phase:
  // every SCL release is followed by a 'wait 1 SCL' (clock stretching honoured)
  always @(posedge clk) if (fv && fr && rst_n && !$past(soft_rst) && $fell(scl_hold))
    assert (rd[15:13] == 3'd1 && rd[2:0] == 3'd6 && rd[8]);
  always @(posedge clk) begin
    cover (fv && $rose(sda_hold) && !scl_hold);     // a START condition is reachable
    cover (fv && $fell(sda_hold) && !scl_hold);     // a STOP condition is reachable
  end
endmodule
