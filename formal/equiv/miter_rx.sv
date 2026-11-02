// Unit-level sequential-equivalence miter for usb_rx mutants (tools/equiv_usb_unit.py).
// Inputs are free (en, D+/D- decoded as dj/dk, never both); the bit time is static, 4 or 32 clocks,
// as in usb_dev (D12). Outputs are compared exactly where usb_dev consumes them: pkt_start, pkt_end and
// byte_v always; byte_d only with byte_v (usb_dev.v packet capture); pkt_ok, crc5_ok, crc16_ok only with
// pkt_end (every use in usb_dev is inside `if (pkt_end && ...)`). PASS = no usb_dev-visible difference.
`default_nettype none
module miter_rx (input wire clk, input wire en, input wire dj, input wire dk);
  reg init = 1'b1; always @(posedge clk) init <= 1'b0;
  wire rst_n = !init;
  (* anyconst *) reg f_ls; wire [4:0] last = f_ls ? 5'd31 : 5'd3;
  always @(*) assume (!(dj && dk));
  wire bv_a, ps_a, pe_a, ok_a, c5_a, c16_a, bv_b, ps_b, pe_b, ok_b, c5_b, c16_b; wire [7:0] bd_a, bd_b;
  usb_rx   a (.clk(clk), .rst_n(rst_n), .en(en), .last(last), .dj(dj), .dk(dk), .byte_v(bv_a), .byte_d(bd_a),
              .pkt_start(ps_a), .pkt_end(pe_a), .pkt_ok(ok_a), .crc5_ok(c5_a), .crc16_ok(c16_a));
  usb_rx_m b (.clk(clk), .rst_n(rst_n), .en(en), .last(last), .dj(dj), .dk(dk), .byte_v(bv_b), .byte_d(bd_b),
              .pkt_start(ps_b), .pkt_end(pe_b), .pkt_ok(ok_b), .crc5_ok(c5_b), .crc16_ok(c16_b));
  always @(*) if (!init) begin
    R_ev:   assert (bv_a == bv_b && ps_a == ps_b && pe_a == pe_b);
    R_byte: assert (!bv_a || bd_a == bd_b);
    R_end:  assert (!pe_a || (ok_a == ok_b && c5_a == c5_b && c16_a == c16_b));
  end
endmodule
