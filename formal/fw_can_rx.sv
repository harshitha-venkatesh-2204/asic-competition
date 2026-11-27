// CAN listen-only receiver proof for firmware/can_rx.pe (firmware on the real pe_core.v).
// Scope: run=1, clkdiv=0 (1 tick per clock; a constant clkdiv only stretches time uniformly,
// core property R2). RXD (pins_in[1]: any bus, any glitch, any sender), all other pin inputs,
// the host's TX bytes, soft_rst and rst_n are free.
// Host assumption: the RX FIFO is not full when a PUSH executes (the host keeps popping;
// docs/PROTOCOLS.md says it must: a full FIFO stalls `push` and breaks the bit timing).
// Claims, unbounded (k-induction):
//   R1 listen-only: no pin is ever driven (pins_oe == 0: TXD and every other pin stay released)
//   R2 bit grid: every bus sample (the `in RXD` at label bit) is taken 12 ticks (75 % of a 16-tick
//      bit) after the SOF edge, mod 16, and consecutive samples of a frame are exactly 16 ticks apart
//      (no bit is skipped or sampled twice)
//   R3 end of frame: the receiver stops (label eof) only after 7 recessive samples in a row, or on a
//      false SOF (the very first sample, the SOF bit, was already recessive: a glitch)
//   R4 byte framing: every PUSH carries exactly 8 bits (bus samples, plus 1-fills in the last byte)
`default_nettype none
module fw_can_rx (input wire clk, rst_n, run, soft_rst, input wire [15:0] clkdiv,
  input wire tx_we, input wire [7:0] tx_wdata, input wire rx_re, input wire [7:0] pins_in);
`include "fw_common.vh"
`include "can_rx_labels.vh"
  wire is_push = rd[15:13] == 3'd5 && rd[8:6] == 3'd1;   // the instruction at pc is a PUSH
  always @(*) begin
    assume (run && clkdiv == 0);
    if (is_push) assume (!rxf);
  end
  wire now = f_dly == 0;                                   // the instruction at pc executes this tick
  wire samp = pc == `FW_BIT && now;
  reg m_on; reg [3:0] m_ph, m_n; reg [1:0] m_k; reg [4:0] m_g; reg [2:0] m_rc;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin m_on <= 0; m_ph <= 0; m_k <= 0; m_g <= 0; m_rc <= 0; m_n <= 0; end
    else if (soft_rst || pc == `FW_TOP) begin m_on <= 0; m_ph <= 0; m_k <= 0; m_g <= 0; m_rc <= 0; m_n <= 0; end
    else if (pc == `FW_TOP + 1 && !m_on) begin              // first tick after the WAIT saw the SOF edge
      m_on <= 1; m_ph <= 2; m_k <= 0; m_g <= (m_g == 31) ? 5'd31 : m_g + 1'b1; m_rc <= 0; m_n <= 0;
    end else begin
      m_ph <= m_ph + 1'b1;
      m_g <= samp ? 5'd1 : (m_g == 31) ? 5'd31 : m_g + 1'b1;
      if (samp) begin m_k <= (m_k == 2) ? 2'd2 : m_k + 1'b1; m_n <= (m_n == 15) ? 4'd15 : m_n + 1'b1; end
      if (pc == `FW_BIT + 1 && now) m_rc <= f_lb ? ((m_rc == 7) ? 3'd7 : m_rc + 1'b1) : 3'd0;
      if (pc == `FW_PAD && now) m_n <= (m_n == 15) ? 4'd15 : m_n + 1'b1;
      if (is_push && now) m_n <= 0;
    end
`include "can_rx_xinv.vh"
  always @(*) if (rst_n) begin
    assert (f_inv);                                                    // R0 generated invariant
    assert (poe == 0);                                                 // R1
    if (samp) assert (m_on && m_ph == 12 && (m_k == 0 || m_g == 16));  // R2
    if (pc == `FW_EOF && now) assert (m_rc == 7 || (m_k == 1 && m_rc == 1)); // R3
    if (is_push && now) assert (m_n == 8);                             // R4
  end
  always @(posedge clk) begin
    cover (pc == `FW_EOF && now && m_rc == 7 && m_k == 2);             // a real frame ended
    cover (is_push && now && m_k == 2);                                // a byte of a frame pushed
  end
endmodule
