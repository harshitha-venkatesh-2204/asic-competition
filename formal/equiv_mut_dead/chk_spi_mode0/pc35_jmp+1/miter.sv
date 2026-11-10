`default_nettype none
module miter (input wire clk, rst_n, soft_rst, input wire tx_we, input wire [7:0] tx_wdata, input wire rx_re,
  input wire [7:0] pins_in, input wire viol_clr, input wire [15:0] seed);
  wire [7:0] ao, ae, bo, be; wire ah, bh, av, bv; wire [5:0] ac, bc;
  wire [5:0] apc, bpc;
  wire [3:0] fdao, fdbo; wire [7:0] fxao, fxbo, fyao, fybo; wire flao, flbo, ffao, ffbo; wire [15:0] ard, brd;
`define PORTS(o,e,h,v,c,p,r) .clk(clk), .rst_n(rst_n), .run(1'b1), .soft_rst(soft_rst), .clkdiv(16'd0), \
    .imem_we(1'b0), .imem_waddr(6'd0), .imem_wdata(16'd0), .imem_raddr(p), .imem_rdata(r), \
    .tx_we(tx_we), .tx_wdata(tx_wdata), .tx_full(), .tx_empty(), .rx_re(rx_re), .rx_rdata(), .rx_empty(), .rx_full(), \
    .pins_in(pins_in), .pins_out(o), .pins_oe(e), .flag(), .halted(h), .pc(p), .viol_clr(viol_clr), .seed(seed), \
    .viol_valid(v), .viol_code(c), .viol_pc(), .viol_ts(), .viol_cnt(), .fz_cnt(), \
    .f_dly(fd``o), .f_x(fx``o), .f_y(fy``o), .f_lb(fl``o), .f_fz(ff``o)
  pe_core   #(.AW(6)) A (`PORTS(ao,ae,ah,av,ac,apc,ard));
  pe_core_b #(.AW(6)) B (`PORTS(bo,be,bh,bv,bc,bpc,brd));
  always @(*) if (rst_n) begin
    M_pins: assert ((ao & ae) == (bo & be));
    M_oe:   assert (ae == be);
    M_viol: assert (av == bv && (!av || ac == bc));
    M_halt: assert (ah == bh);
    M_dead: assert (apc != 35 && (apc != 34 || fxao != 0));
    M_lock: assert (apc == bpc && fxao == fxbo && fyao == fybo && fdao == fdbo && flao == flbo && ffao == ffbo);
  end
endmodule
