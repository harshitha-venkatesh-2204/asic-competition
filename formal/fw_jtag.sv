// JTAG probe proof for firmware/jtag.pe (firmware on the real pe_core.v).
// Scope: run=1, clkdiv=0 (1 tick per clock; a constant clkdiv only stretches time uniformly,
// core property R2). Host bytes (any TMS/TDI stream), TDO (pins_in free), FIFO timing, soft_rst
// and rst_n are free.
// Claims, unbounded (k-induction):
//   J1 only TCK, TMS and TDI (P0-P2) are driven, never TDO; once TCK is driven it stays driven;
//      the firmware never halts
//   J2 TMS and TDI change only while TCK is low (in that tick and the one before)
//   J3 TMS and TDI are stable for >= 2 ticks before every TCK rising edge; TCK high is exactly
//      2 ticks and TCK low >= 3 ticks (so hold after the rising edge is >= 2 ticks)
`default_nettype none
module fw_jtag (input wire clk, rst_n, run, soft_rst, input wire [15:0] clkdiv,
  input wire tx_we, input wire [7:0] tx_wdata, input wire rx_re, input wire [7:0] pins_in);
`include "fw_common.vh"
  always @(*) assume (run && clkdiv == 0);
  wire c = poe[0] ? pout[0] : 1'b0;
  wire [3:0] d = {poe[2:1], pout[2:1]};
  reg m_pc, m_cd; reg [3:0] m_pd; reg [1:0] m_t, m_sd;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin m_pc <= 0; m_pd <= 0; m_t <= 3; m_sd <= 3; m_cd <= 0; end
    else if (soft_rst) begin m_pc <= 0; m_pd <= 0; m_t <= 3; m_sd <= 3; m_cd <= 0; end
    else begin
      m_pc <= c; m_pd <= d; m_cd <= m_cd | poe[0];
      if (c != m_pc) m_t <= 0; else if (m_t != 3) m_t <= m_t + 1'b1;
      if (d != m_pd) m_sd <= 0; else if (m_sd != 3) m_sd <= m_sd + 1'b1;
    end
`include "jtag_xinv.vh"
  always @(*) if (rst_n) begin
    assert (f_inv);                                                   // J0 generated invariant
    assert (!halted && poe[7:3] == 0 && (!m_cd || poe[0]));           // J1
    if (d != m_pd) assert (!c && !m_pc);                              // J2
    if (!m_pc && c) assert (m_sd >= 1 && d == m_pd && m_t >= 2);      // J3 setup, low >= 3
    if (m_pc && !c) assert (m_t == 1);                                // J3 high = 2 ticks
  end
  always @(posedge clk) begin
    cover (!m_pc && c && poe[1] && pout[1]);                          // a rising edge with TMS=1
    cover (!m_pc && c && poe[2] && pout[2]);                          // a rising edge with TDI=1
  end
endmodule
