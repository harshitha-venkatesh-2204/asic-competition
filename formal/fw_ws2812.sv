// WS2812 bit-timing proof for firmware/ws2812.pe (no RTL change; firmware runs on the real core).
// Scope: run=1, clkdiv=0 (1 tick per clock; by core property R2 a constant clkdiv only stretches
// time uniformly). Host data, FIFO levels/timing, soft_rst and rst_n are free.
// Claims, for any data and any host behaviour (including FIFO underrun), unbounded:
//   W1 every high pulse on DIN lasts exactly 3 or 6 ticks (T0H / T1H, nothing else),
//   W2 inside a byte every bit period (high + following low) is exactly 10 ticks,
//   W3 at a byte boundary the period is >= 10 ticks (it stretches only while PULL waits),
//   W4 only DIN (P0) is ever driven and the firmware never halts.
`default_nettype none
module fw_ws2812 (input wire clk, rst_n, run, soft_rst, input wire [15:0] clkdiv,
  input wire tx_we, input wire [7:0] tx_wdata, input wire rx_re, input wire [7:0] pins_in);
`include "fw_common.vh"
  always @(*) assume (run && clkdiv == 0);
  wire din = pout[0];
  reg m_p; reg [2:0] m_h, m_hl, m_bi; reg [3:0] m_l;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin m_p <= 0; m_h <= 0; m_l <= 0; m_hl <= 0; m_bi <= 0; end
    else if (soft_rst) begin m_p <= 0; m_h <= 0; m_l <= 0; m_hl <= 0; m_bi <= 0; end
    else begin
      m_p <= din;
      if (m_p && !din) begin m_hl <= m_h; m_l <= 1; m_bi <= m_bi + 1'b1; end
      else if (!m_p && din) m_h <= 1;
      else if (din) begin if (m_h != 7) m_h <= m_h + 1'b1; end
      else begin if (m_l != 15) m_l <= m_l + 1'b1; end
    end
`include "ws2812_xinv.vh"
  wire [4:0] per = m_hl + m_l;
  always @(*) if (rst_n) begin
    assert (f_inv);                                         // W0 generated invariant
    assert (!halted && poe[7:1] == 0);                      // W4
    if (m_p && !din) assert (m_h == 3 || m_h == 6);         // W1
    if (!m_p && din && m_hl != 0) begin
      if (m_bi != 0) assert (per == 10);                    // W2
      else assert (per >= 10);                              // W3
    end
  end
  always @(posedge clk) begin
    cover (m_p && !din && m_h == 3);                        // a '0' bit
    cover (m_p && !din && m_h == 6);                        // a '1' bit
    cover (!m_p && din && m_hl != 0 && m_bi == 0 && per == 10); // seamless byte boundary
  end
endmodule
