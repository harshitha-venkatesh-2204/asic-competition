// shared harness body: instantiates pe_core with the firmware ROM and names the state
  wire [7:0] pout, poe, rxd; wire [5:0] pc; wire txf, txe, rxe, rxf, flag, halted; wire [15:0] rd;
  wire viol_valid; wire [5:0] viol_code, viol_pc; wire [15:0] viol_ts, fz_cnt; wire [7:0] viol_cnt;
`ifndef FW_FREE_VIOL
  wire viol_clr = 1'b0; wire [15:0] seed = 16'hACE1;
`endif
  wire [3:0] f_dly; wire [7:0] f_x, f_y; wire f_lb, f_fz;
  pe_core #(.AW(6)) core (.clk(clk), .rst_n(rst_n), .run(run), .soft_rst(soft_rst), .clkdiv(clkdiv),
    .imem_we(1'b0), .imem_waddr(6'd0), .imem_wdata(16'd0), .imem_raddr(pc), .imem_rdata(rd),
    .tx_we(tx_we), .tx_wdata(tx_wdata), .tx_full(txf), .tx_empty(txe),
    .rx_re(rx_re), .rx_rdata(rxd), .rx_empty(rxe), .rx_full(rxf),
    .pins_in(pins_in), .pins_out(pout), .pins_oe(poe), .flag(flag), .halted(halted), .pc(pc),
    .viol_clr(viol_clr), .seed(seed), .viol_valid(viol_valid), .viol_code(viol_code), .viol_pc(viol_pc),
    .viol_ts(viol_ts), .viol_cnt(viol_cnt), .fz_cnt(fz_cnt),
    .f_dly(f_dly), .f_x(f_x), .f_y(f_y), .f_lb(f_lb), .f_fz(f_fz));
  wire [5:0] c_pc = pc; wire [3:0] c_dly = f_dly; wire [7:0] c_out = pout, c_oe = poe;
  wire [7:0] c_x = f_x, c_y = f_y; wire c_lb = f_lb, c_halted = halted;
  reg fv = 0, fr = 0;
  always @(posedge clk) begin fv <= 1; fr <= rst_n; end
  // I0b firmware has no FUZZ instruction: the fuzzer stays disarmed (strengthens induction)
  always @(*) if (rst_n) assert (!f_fz);
