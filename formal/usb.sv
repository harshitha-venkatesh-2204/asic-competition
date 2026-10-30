// Formal harness for the USB bit layer: usb_tx looped back into usb_rx (P = 4 clocks/bit = full speed; the
// RTL needs P >= 4). Unbounded proof with PDR (abc pdr), no hand-written invariants.
//  B1 line never stays at one J/K level longer than 7 bit times (bit stuffing works)
//  B2 every byte the receiver delivers equals the byte sent (PID byte, then payload)
//  B3 the packet ends with pkt_ok, a valid CRC16 residual and exactly len+3 bytes
//  B4 the transmitter always finishes (busy drops within a bounded time)
`default_nettype none
module usb_fv (input wire clk);
  reg init = 1; always @(posedge clk) init <= 0;
  wire rst_n = !init;
  (* anyconst *) reg [3:0] pid; (* anyconst *) reg [3:0] len;
  (* anyconst *) reg [63:0] payload;
  (* anyseq *) reg start_i;
  reg sent = 0;
  wire start = start_i && !sent && rst_n;
  always @(posedge clk) if (start) sent <= 1;
  always @(*) assume(len <= `LMAX);

  wire [3:0] idx; wire busy, oe, k, se0;
  wire [7:0] data = payload[{idx[2:0], 3'b000} +: 8];
  usb_tx tx (.clk(clk), .rst_n(rst_n), .last(5'd3), .start(start), .pid(pid), .len(len), .crc_en(1'b1),
             .idx(idx), .data(data), .busy(busy), .oe(oe), .drv_k(k), .drv_se0(se0));
  wire dj = !oe || (!k && !se0), dk = oe && k && !se0;
  wire bv, ps, pe, pok, c5ok, c16ok; wire [7:0] bd;
  usb_rx rx (.clk(clk), .rst_n(rst_n), .en(1'b1), .half(5'd1), .last(5'd3), .dj(dj), .dk(dk),
             .byte_v(bv), .byte_d(bd), .pkt_start(ps), .pkt_end(pe), .pkt_ok(pok), .crc5_ok(c5ok), .crc16_ok(c16ok));

  // B1
  reg [4:0] same = 0; reg pl = 0;
  always @(posedge clk) begin
    pl <= k;
    same <= (!oe || se0 || k != pl) ? 5'd0 : (same == 5'd31 ? same : same + 5'd1);
  end
  always @(*) if (rst_n) assert(same <= 5'd28);

  // B2/B3
  reg [3:0] ri = 0; reg ended = 0;
  always @(posedge clk) begin
    if (ps) ri <= 0; else if (bv && ri != 4'd15) ri <= ri + 4'd1;
    if (pe) ended <= 1;
  end
  always @(posedge clk) if (rst_n && bv) begin
    if (ri == 0) assert(bd == {~pid, pid});
    else if (ri <= len) assert(bd == payload[{ri[2:0] - 3'd1, 3'b000} +: 8]);
  end
  always @(posedge clk) if (rst_n && pe) assert(pok && c16ok && ri == len + 4'd3 && sent);
  // B4: transmitter finishes in bounded time
  reg [9:0] age = 0;
  always @(posedge clk) age <= busy ? age + 10'd1 : 10'd0;
  always @(*) assert(age < 10'd400);
  always @(*) if (rst_n) cover(ended && len == `LMAX && !busy);
endmodule
