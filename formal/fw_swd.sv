// SWD probe proof for firmware/swd.pe (firmware on the real pe_core.v).
// Scope: run=1, clkdiv=0 (1 tick per clock; a constant clkdiv only stretches time uniformly,
// core property R2). Host commands and data (raw sequences, requests, control bytes), the
// target's answers on SWDIO (pins_in free), FIFO timing, soft_rst and rst_n are all free.
// Claims, unbounded (k-induction):
//   S1 only SWCLK (P0) and SWDIO (P1) are driven; once SWCLK is driven it stays driven; the
//      firmware never halts
//   S2 the probe changes SWDIO (drive or release) only while SWCLK is low (in that tick and the
//      one before), so SWDIO is stable for >= 1 tick on both sides of every rising edge
//   S3 every SWCLK low phase is exactly 2 ticks, every high phase >= 3 ticks
//   S4 turnaround discipline (ADIv5): after the probe releases SWDIO it stays released for the
//      next 5 SWCLK rising edges (turnaround + 3 ACK bits + turnaround); if it is still released
//      at the 6th (a read), it stays released through the 38th (32 data + parity + turnaround).
//      So the probe never drives while an ADIv5 target may be driving.
`default_nettype none
module fw_swd (input wire clk, rst_n, run, soft_rst, input wire [15:0] clkdiv,
  input wire tx_we, input wire [7:0] tx_wdata, input wire rx_re, input wire [7:0] pins_in);
`include "fw_common.vh"
  always @(*) assume (run && clkdiv == 0);
  wire c = poe[0] ? pout[0] : 1'b1;
  wire [1:0] d = {poe[1], pout[1]};
  reg m_pc, m_rd, m_cd; reg [1:0] m_pd, m_t; reg [5:0] m_r;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin m_pc <= 1; m_pd <= 0; m_t <= 3; m_r <= 0; m_rd <= 0; m_cd <= 0; end
    else if (soft_rst) begin m_pc <= 1; m_pd <= 0; m_t <= 3; m_r <= 0; m_rd <= 0; m_cd <= 0; end
    else begin
      m_pc <= c; m_pd <= d; m_cd <= m_cd | poe[0];
      if (c != m_pc) m_t <= 0; else if (m_t != 3) m_t <= m_t + 1'b1;
      if (m_pd[1] && !d[1]) begin m_r <= 1; m_rd <= 0; end
      else if (!m_pc && c && m_r != 0) begin
        if (m_r == 6) begin m_rd <= !d[1]; m_r <= d[1] ? 6'd0 : 6'd7; end
        else if (m_r < 38) m_r <= m_r + 1'b1;
        else m_r <= 0;
      end
    end
`include "swd_xinv.vh"
  always @(*) if (rst_n) begin
    assert (f_inv);                                                   // S0 generated invariant
    assert (!halted && poe[7:2] == 0 && (!m_cd || poe[0]));           // S1
    if (d != m_pd) assert (!c && !m_pc);                              // S2
    if (m_pc && !c) assert (m_t >= 2);                                // S3 high >= 3 ticks
    if (!m_pc && c) begin
      assert (m_t == 1);                                              // S3 low = 2 ticks
      if (m_r >= 1 && m_r <= 5) assert (!d[1]);                       // S4 turnaround + ACK
      if (m_r >= 7 && m_r <= 38 && m_rd) assert (!d[1]);              // S4 read phase
    end
  end
  always @(posedge clk) begin
    cover (!m_pc && c && m_r == 7 && m_rd);                           // a read data phase starts
    cover (!m_pc && c && m_r == 6 && d[1]);                           // a write / no-data path
  end
endmodule
