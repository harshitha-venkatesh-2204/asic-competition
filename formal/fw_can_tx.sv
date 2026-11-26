// CAN transmitter proof for firmware/can_tx.pe (firmware on the real pe_core.v).
// Scope: run=1, clkdiv=0 (1 tick per clock; a constant clkdiv only stretches time uniformly,
// core property R2). Host bytes (any header, any bit stream), RXD (pins_in[1]: any bus, any
// other node), soft_rst and rst_n are free. TXD reads back what the engine drives (push-pull pad).
// Host assumption: the TX FIFO is not empty at the mid-frame `pull` (label more) and the RX FIFO is
// not full at `fpush` (the host keeps both FIFOs serviced; docs/PROTOCOLS.md says it must).
// Claims, unbounded (k-induction):
//   K1 only TXD (P0) is ever driven
//   K2 bit grid: every TXD level change after the first one is a multiple of 16 ticks after the
//      previous change (the edges of a frame lie on one 16-tick grid; released = recessive)
//   K3 arbitration: once the engine has taken an arbitration-lost branch (lostA / lostB), TXD stays
//      recessive until a soft reset
//   K4 once the transmitter has reached the ACK slot (label ackslot), TXD stays recessive until a
//      soft reset (it never drives the ACK slot, ACK delimiter, EOF or anything after)
// After K3/K4 apply, the grid tracking of K2 stops (one tick later: the edge at the ACK slot is checked).
`default_nettype none
module fw_can_tx (input wire clk, rst_n, run, soft_rst, input wire [15:0] clkdiv,
  input wire tx_we, input wire [7:0] tx_wdata, input wire rx_re, input wire [7:0] pins_in);
`include "fw_common.vh"
`include "can_tx_labels.vh"
  always @(*) begin
    assume (run && clkdiv == 0);
    assume (pins_in[0] == pout[0]);
    if (pc == `FW_MORE) assume (!txe);
    if (pc == `FW_FPUSH) assume (!rxf);
  end
  wire v = poe[0] ? pout[0] : 1'b1;
  reg m_ptx, m_on, m_lost, m_end; reg [3:0] m_t;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin m_ptx <= 1; m_on <= 0; m_t <= 0; m_lost <= 0; m_end <= 0; end
    else if (soft_rst) begin m_ptx <= 1; m_on <= 0; m_t <= 0; m_lost <= 0; m_end <= 0; end
    else begin
      m_ptx <= v;
      if (m_lost || m_end) begin m_on <= 0; m_t <= 0; end
      else if (v != m_ptx) begin m_on <= 1; m_t <= 0; end
      else if (m_on) m_t <= m_t + 1'b1;
      if ((pc == `FW_LOSTA || pc == `FW_LOSTB) && f_dly == 0) m_lost <= 1;
      if (pc == `FW_ACKSLOT && f_dly == 0) m_end <= 1;
    end
`include "can_tx_xinv.vh"
  always @(*) if (rst_n) begin
    assert (f_inv);                                          // K0 generated invariant
    assert (poe[7:1] == 0);                                  // K1
    if (v != m_ptx && m_on) assert (m_t == 15);              // K2
    if (m_lost) assert (v);                                  // K3
    if (m_end) assert (v);                                   // K4
  end
  always @(posedge clk) begin
    cover (m_lost && pc == `FW_BIT);                         // lost, now receiving the winner
    cover (m_end && !m_lost && pc == `FW_BIT);               // transmitted to the end, sampling the ACK slot
  end
endmodule
