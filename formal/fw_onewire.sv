// 1-Wire master timing proof for firmware/onewire.pe (firmware on the real pe_core.v).
// Scope: run=1, clkdiv=0 (1 tick per clock; a constant clkdiv only stretches time uniformly,
// core property R2). Host data (byte counts and values), slave answers on DQ (pins_in free),
// TX FIFO timing, soft_rst and rst_n are free. Assumed: the RX FIFO is never full (the host pops
// it); a PUSH stall would only lengthen a release, never shorten a pulse.
// Claims, unbounded (k-induction):
//   O1 DQ is only ever pulled low (open drain): pins_out[7] == 0, and only P7 is driven
//   O2 every low pulse the master drives lasts exactly 6 (write-1/read), 60 (write-0) or 482
//      (reset) ticks, nothing else
//   O3 after a reset pulse the line is released >= 480 ticks before the next low (tRSTH)
//   O4 after a slot the line is released >= 10 ticks before the next low (slot recovery)
//   O5 the firmware never halts
`default_nettype none
module fw_onewire (input wire clk, rst_n, run, soft_rst, input wire [15:0] clkdiv,
  input wire tx_we, input wire [7:0] tx_wdata, input wire rx_re, input wire [7:0] pins_in);
`include "fw_common.vh"
  always @(*) assume (run && clkdiv == 0 && !rxf);
  wire d = poe[7];
  reg m_p, m_k; reg [8:0] m_c;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin m_p <= 0; m_c <= 480; m_k <= 1; end
    else if (soft_rst) begin m_p <= 0; m_c <= 480; m_k <= 1; end
    else begin
      m_p <= d;
      if (m_p != d) begin
        if (m_p) m_k <= (m_c == 482);
        m_c <= 1;
      end else if (d) begin if (m_c != 511) m_c <= m_c + 1'b1; end
      else if (m_c < (m_k ? 9'd480 : 9'd10)) m_c <= m_c + 1'b1;
    end
`include "onewire_xinv.vh"
  always @(*) if (rst_n) begin
    assert (f_inv);                                         // O0 generated invariant
    assert (!halted && poe[6:0] == 0 && !pout[7]);          // O1, O5
    if (m_p && !d) assert (m_c == 6 || m_c == 60 || m_c == 482);   // O2
    if (!m_p && d) assert (m_c >= (m_k ? 9'd480 : 9'd10));  // O3, O4
  end
  always @(posedge clk) begin
    cover (m_p && !d && m_c == 482);                        // a reset pulse
    cover (m_p && !d && m_c == 60);                         // a write-0
    cover (m_p && !d && m_c == 6);                          // a write-1 / read slot
  end
endmodule
