// Unit-level sequential-equivalence miter for usb_tx mutants (tools/equiv_usb_unit.py).
// Environment = what usb_dev proves about its tx interface: payload length <= 8 (D4) and a non-empty
// payload always has crc_en = 1 (D15); start/pid/data are otherwise free; bit time static 4 or 32.
// Every output (busy, oe, drv_k, drv_se0, idx) is compared in every cycle.
`default_nettype none
module miter_tx (input wire clk, input wire start, input wire [3:0] pid, input wire [3:0] len,
                 input wire crc_en, input wire [7:0] data);
  reg init = 1'b1; always @(posedge clk) init <= 1'b0;
  wire rst_n = !init;
  (* anyconst *) reg f_ls; wire [4:0] last = f_ls ? 5'd31 : 5'd3;
  always @(*) assume (len <= 4'd8 && (len == 4'd0 || crc_en));
  wire by_a, oe_a, k_a, s_a, by_b, oe_b, k_b, s_b; wire [2:0] ix_a, ix_b;
  usb_tx   a (.clk(clk), .rst_n(rst_n), .last(last), .start(start), .pid(pid), .len(len), .crc_en(crc_en),
              .idx(ix_a), .data(data), .busy(by_a), .oe(oe_a), .drv_k(k_a), .drv_se0(s_a));
  usb_tx_m b (.clk(clk), .rst_n(rst_n), .last(last), .start(start), .pid(pid), .len(len), .crc_en(crc_en),
              .idx(ix_b), .data(data), .busy(by_b), .oe(oe_b), .drv_k(k_b), .drv_se0(s_b));
  always @(*) if (!init) begin
    T_out: assert (by_a == by_b && oe_a == oe_b && k_a == k_b && s_a == s_b && ix_a == ix_b);
  end
endmodule
