// Closure lemma for formal/usb.sv (prove mode, k-induction). The link starts in an arbitrary state of
//   Q1: packet delivered, everything idle             (no further start: sent = 1)
//   Q0: never started, everything idle                (no start in this harness either)
// and must stay there for ever without any receiver output (so B1-B4 hold trivially).
// Q0 pins every register that a later packet start reads (tx: busy/oe/drv_k/drv_se0 - all other tx
// state is loaded by start; rx: st/zeros/lastk/pline/cnt - all other rx state is loaded at SYNC),
// leaving only rx.cnt in 0..3 free: those are exactly the 4 phases the start window of usb.sv covers.
`default_nettype none
module usb_q (input wire clk);
  wire [2:0] idx; wire busy, oe, k, se0;
  usb_tx tx (.clk(clk), .rst_n(1'b1), .last(5'd3), .start(1'b0), .pid(4'd0), .len(4'd0), .crc_en(1'b1),
             .idx(idx), .data(8'd0), .busy(busy), .oe(oe), .drv_k(k), .drv_se0(se0));
  wire dj = !oe || (!k && !se0), dk = oe && k && !se0;
  wire bv, ps, pe, pok, c5ok, c16ok; wire [7:0] bd;
  wire [1:0] st, pline; wire [2:0] zeros; wire lastk; wire [4:0] rcnt;
  usb_rx rx (.clk(clk), .rst_n(1'b1), .en(1'b1), .half(5'd1), .last(5'd3), .dj(dj), .dk(dk),
             .byte_v(bv), .byte_d(bd), .pkt_start(ps), .pkt_end(pe), .pkt_ok(pok), .crc5_ok(c5ok), .crc16_ok(c16ok),
             .f_st(st), .f_zeros(zeros), .f_lastk(lastk), .f_cnt(rcnt), .f_pline(pline));
  wire idle = !busy && !oe && !k && !se0 && st == 0 && zeros == 0 && !lastk && pline == 2'b01 && rcnt <= 5'd3
              && !bv && !ps && !pe;
  always @(*) if ($initstate) assume(idle);
  always @(*) assert(idle);
endmodule
