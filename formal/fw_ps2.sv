// PS/2 device->host frame proof for firmware/ps2_device.pe (firmware on the real pe_core.v).
// Scope: run=1, clkdiv=0 (1 tick per clock; a constant clkdiv only stretches time uniformly,
// core property R2). Host data, FIFO timing, soft_rst and rst_n are free. Assumed: the host
// neither inhibits nor drives DATA during the proof, so both open-drain lines read back what the
// device drives (CLK/DATA = 0 iff oe). Host inhibit is covered in simulation (test_protocols).
// Claims, unbounded (k-induction), for every byte value:
//   P1 every frame is start 0, 8 data bits, ODD parity, stop 1 (sampled on CLK falling edges)
//   P2 inside a frame every CLK high and low phase is exactly 4 ticks (40 us at 10 us/tick)
//   P3 DATA changes only while CLK is high, >= 1 tick after CLK rose and >= 1 tick before it falls
//   P4 lines are only ever pulled low (open drain), only P6/P7 are driven, never halts
`default_nettype none
module fw_ps2 (input wire clk, rst_n, run, soft_rst, input wire [15:0] clkdiv,
  input wire tx_we, input wire [7:0] tx_wdata, input wire rx_re, input wire [7:0] pins_in);
`include "fw_common.vh"
  always @(*) begin
    assume (run && clkdiv == 0);
    assume (pins_in[6] == !poe[6] && pins_in[7] == !poe[7]);
  end
  wire c = !poe[6], d = !poe[7];
  reg m_pc, m_pd, m_par; reg [2:0] m_t; reg [1:0] m_sd; reg [3:0] m_n;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin m_pc <= 1; m_pd <= 1; m_t <= 7; m_sd <= 3; m_n <= 0; m_par <= 0; end
    else if (soft_rst) begin m_pc <= 1; m_pd <= 1; m_t <= 7; m_sd <= 3; m_n <= 0; m_par <= 0; end
    else begin
      m_pc <= c; m_pd <= d;
      if (d != m_pd) m_sd <= 0; else if (m_sd != 3) m_sd <= m_sd + 1'b1;
      if (c != m_pc) begin
        m_t <= 0;
        if (!c) begin
          if (m_n >= 1 && m_n <= 8) m_par <= m_par ^ d;
          if (m_n == 0) m_par <= 0;
          m_n <= m_n + 1'b1;
        end else if (m_n == 11) m_n <= 0;
      end else if (m_t != 7) m_t <= m_t + 1'b1;
    end
`include "ps2_device_xinv.vh"
  always @(*) if (rst_n) begin
    assert (f_inv);                                                   // P0 generated invariant
    assert (!halted && poe[5:0] == 0 && !pout[6] && !pout[7]);        // P4
    if (d != m_pd) assert (c && m_pc && m_t >= 1);                    // P3 (after rise)
    if (m_pc && !c) begin
      assert (m_sd >= 1);                                             // P3 (before fall)
      if (m_n >= 1 && m_n <= 10) assert (m_t == 3);                   // P2 high = 4 ticks
      if (m_n == 0) assert (!d);                                      // P1 start
      if (m_n == 9) assert (m_par ^ d);                               // P1 odd parity
      if (m_n == 10) assert (d);                                      // P1 stop
    end
    if (!m_pc && c && m_n >= 1 && m_n <= 11) assert (m_t == 3);       // P2 low = 4 ticks
  end
  always @(posedge clk) begin
    cover (m_pc && !c && m_n == 10 && d);                             // a complete frame
    cover (m_pc && !c && m_n == 9 && d);                              // parity bit 1
    cover (m_pc && !c && m_n == 9 && !d);                             // parity bit 0
  end
endmodule
