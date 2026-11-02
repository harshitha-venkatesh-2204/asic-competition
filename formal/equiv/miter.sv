// Sequential equivalence miter for a USB mutant (tools/equiv_usb_mutant.py): the original usb_dev
// and the mutated copy (modules renamed *_m) get the same free inputs (D+/D-, en, ls; reset low in
// cycle 0 only); every output must be equal in every cycle. PASS (PDR/k-induction) = the mutant is
// equivalent at the usb_dev boundary for ALL input sequences, i.e. no test can ever kill it.
`default_nettype none
module miter (input wire clk, input wire en, input wire ls, input wire dp_i, input wire dm_i);
  reg init = 1'b1; always @(posedge clk) init <= 1'b0;
  wire rst_n = !init;
  wire dp_a, dm_a, oe_a, pu_a, cf_a, dp_b, dm_b, oe_b, pu_b, cf_b;
  wire [6:0] ad_a, ad_b; wire [7:0] lr_a, lr_b, pk_a, pk_b;
  usb_dev   a (.clk(clk), .rst_n(rst_n), .en(en), .ls(ls), .dp_i(dp_i), .dm_i(dm_i), .dp_o(dp_a), .dm_o(dm_a),
               .d_oe(oe_a), .pu_o(pu_a), .addr(ad_a), .configured(cf_a), .last_req(lr_a), .pkts(pk_a));
  usb_dev_m b (.clk(clk), .rst_n(rst_n), .en(en), .ls(ls), .dp_i(dp_i), .dm_i(dm_i), .dp_o(dp_b), .dm_o(dm_b),
               .d_oe(oe_b), .pu_o(pu_b), .addr(ad_b), .configured(cf_b), .last_req(lr_b), .pkts(pk_b));
`ifdef STATIC_LS
  (* anyconst *) reg f_ls; always @(*) assume (ls == f_ls);
`endif
  // the pad outputs only matter while driven (top level muxes dp/dm through uio_oe)
  always @(*) if (!init) begin
    E_oe:   assert (oe_a == oe_b);
    E_line: assert (!oe_a || (dp_a == dp_b && dm_a == dm_b));
    E_regs: assert (pu_a == pu_b && ad_a == ad_b && cf_a == cf_b && lr_a == lr_b && pk_a == pk_b);
  end
endmodule
