// P=0 equivalence miter (Direction 2): pe_core with the fuzzer vs a reference copy compiled with
// -DNOFUZZ (fz_hit tied to 0). Same program, same host inputs, same pins. Assumption: every
// FUZZ instruction in the program has P == 0 (any kind). Claim: every output of the core, and its
// formal observation ports, are identical forever, i.e. "fuzz 0" cannot change behavior.
module fuzz_p0_miter (
  input clk, rst_n, run, soft_rst, input [15:0] clkdiv, input tx_we, input [7:0] tx_wdata,
  input rx_re, input [7:0] pins_in, input viol_clr, input [15:0] seed
);
  (* anyconst *) reg [1023:0] prog;   // arbitrary program, held constant
  wire [5:0] pc_a, pc_b;
  wire [15:0] ia = prog[pc_a*16 +: 16], ib = prog[pc_b*16 +: 16];
  // FUZZ = op6, csub 3, arg[6] = 1; require P (arg[3:0]) == 0
  function fz_nonzero(input [15:0] i); fz_nonzero = i[15:13] == 3'd6 && i[8:7] == 2'd3 && i[6] && i[3:0] != 0; endfunction
  always @(*) begin assume (!fz_nonzero(ia)); assume (!fz_nonzero(ib)); end

  reg init = 1;
  always @(posedge clk) init <= 0;
  always @(*) if (init) assume (!rst_n);

`define PORTS(sfx) \
    .clk(clk), .rst_n(rst_n), .run(run), .soft_rst(soft_rst), .clkdiv(clkdiv), \
    .imem_we(1'b0), .imem_waddr(6'd0), .imem_wdata(16'd0), .imem_raddr(6'd0), .imem_rdata(), \
    .tx_we(tx_we), .tx_wdata(tx_wdata), .tx_full(tf``sfx), .tx_empty(te``sfx), .rx_re(rx_re), \
    .rx_rdata(rd``sfx), .rx_empty(re``sfx), .rx_full(rf``sfx), .pins_in(pins_in), \
    .pins_out(po``sfx), .pins_oe(oe``sfx), .flag(fl``sfx), .halted(h``sfx), .pc(pc_``sfx), \
    .viol_clr(viol_clr), .seed(seed), .viol_valid(vv``sfx), .viol_code(vc``sfx), .viol_pc(vp``sfx), \
    .viol_ts(vt``sfx), .viol_cnt(vn``sfx), .fz_cnt(fc``sfx), .wait_stall(ws``sfx), \
    .f_dly(fd``sfx), .f_x(fx``sfx), .f_y(fy``sfx), .f_lb(fb``sfx)

  wire tfa, tea, rea, rfa, fla, ha, vva, wsa, fba; wire [7:0] rda, poa, oea, vna, fxa, fya;
  wire [5:0] vca, vpa; wire [15:0] vta, fca; wire [3:0] fda;
  wire tfb, teb, reb, rfb, flb, hb, vvb, wsb, fbb; wire [7:0] rdb, pob, oeb, vnb, fxb, fyb;
  wire [5:0] vcb, vpb; wire [15:0] vtb, fcb; wire [3:0] fdb;
  pe_core  dut (`PORTS(a), .m_ins(ia));
  pe_ref   ref (`PORTS(b), .m_ins(ib));

  always @(*) if (rst_n && !init) begin
    assert (pc_a == pc_b && poa == pob && oea == oeb && fla == flb && ha == hb);
    assert (tfa == tfb && tea == teb && rea == reb && rfa == rfb && (rea || rda == rdb));   // data of an empty FIFO is undefined
    assert (vva == vvb && vca == vcb && vpa == vpb && vta == vtb && vna == vnb && fca == fcb);
    assert (wsa == wsb && fda == fdb && fxa == fxb && fya == fyb && fba == fbb);
  end
endmodule
