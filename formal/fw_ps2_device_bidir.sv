// PS/2 device, BOTH directions: proof for firmware/ps2_device_bidir.pe on the real pe_core.v.
// Scope: run=1, clkdiv=0, RX FIFO never full (1 tick per clock; a constant clkdiv only stretches time uniformly,
// core property R2). Host data, FIFO timing, soft_rst and rst_n are free.
// Environment (assumed): the host never inhibits CLK during the proof (CLK reads back !oe); the
// host MAY pull DATA low at any time (request-to-send, host->device data bits) EXCEPT inside a
// device->host frame, where PS/2 lets the host abort only by inhibiting CLK. Host inhibit is
// covered in simulation (test_protocols). A frame is host->device (RX) when the device is not
// driving DATA at its first falling edge.
// Claims, unbounded (k-induction), for every byte value and every host DATA behaviour:
//   B1 device->host frames: start 0, 8 data bits, ODD parity, stop 1 (sampled on CLK falling edges)
//   B2 inside every frame, both directions, each CLK high and low phase is exactly 4 ticks (40 us)
//   B3 the device changes DATA only while CLK is high and >= 1 tick after the rise; device->host bits
//      and the start bit are stable >= 2 ticks (20 us) before the fall, the ACK >= 1 tick (10 us;
//      PS/2 asks for >= 5 us)
//   B4 host->device frames: the device never drives DATA during clocks 1..10 (the host owns it),
//      drives the ACK (DATA low) at the 11th falling edge and holds it through the 11th low phase
//   B5 lines are only ever pulled low (open drain), only P6/P7 are driven, never halts
`default_nettype none
module fw_ps2_device_bidir (input wire clk, rst_n, run, soft_rst, input wire [15:0] clkdiv,
  input wire tx_we, input wire [7:0] tx_wdata, input wire rx_re, input wire [7:0] pins_in);
`include "fw_common.vh"
  wire c = !poe[6], d = !poe[7];
  reg m_pc, m_pd, m_par, m_rx; reg [2:0] m_t; reg [1:0] m_sd; reg [3:0] m_n;
  always @(*) begin
    assume (run && clkdiv == 0 && !rxf);                    // host MCU drains the RX FIFO
    assume (pins_in[6] == !poe[6]);                       // host never inhibits CLK
    if (poe[7]) assume (!pins_in[7]);                     // open drain: driven low reads low
    if (m_n >= 1 && !m_rx && !poe[7]) assume (pins_in[7]);  // host silent inside TX frames
  end
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin m_pc <= 1; m_pd <= 1; m_t <= 7; m_sd <= 3; m_n <= 0; m_par <= 0; m_rx <= 0; end
    else if (soft_rst) begin m_pc <= 1; m_pd <= 1; m_t <= 7; m_sd <= 3; m_n <= 0; m_par <= 0; m_rx <= 0; end
    else begin
      m_pc <= c; m_pd <= d;
      if (d != m_pd) m_sd <= 0; else if (m_sd != 3) m_sd <= m_sd + 1'b1;
      if (c != m_pc) begin
        m_t <= 0;
        if (!c) begin
          if (m_n >= 1 && m_n <= 8) m_par <= m_par ^ d;
          if (m_n == 0) begin m_par <= 0; m_rx <= d; end
          m_n <= m_n + 1'b1;
        end else if (m_n == 11) m_n <= 0;
      end else if (m_t != 7) m_t <= m_t + 1'b1;
    end
`include "ps2_device_bidir_xinv.vh"
  always @(*) if (rst_n) begin
    assert (f_inv);                                                   // B0 generated invariant
    assert (!halted && poe[5:0] == 0 && !pout[6] && !pout[7]);        // B5
    if (d != m_pd) assert (c && m_pc && m_t >= 1);                    // B3 (after rise)
    if (m_rx && m_n >= 1 && m_n <= 9) assert (d);                     // B4 host owns DATA
    if (m_rx && m_n == 11) assert (!d);                               // B4 ACK held
    if (m_pc && !c) begin
      if (!m_rx || m_n == 0) assert (m_sd >= 1);                      // B3 (before fall; ACK: >= 1 tick)
      if (m_n >= 1 && m_n <= 10) assert (m_t == 3);                   // B2 high = 4 ticks
      if (!m_rx && m_n == 9) assert (m_par ^ d);                      // B1 odd parity
      if (!m_rx && m_n == 10) assert (d);                             // B1 stop
      if (m_rx && m_n == 10) assert (!d);                             // B4 ACK at 11th fall
    end
    if (!m_pc && c && m_n >= 1 && m_n <= 11) assert (m_t == 3);       // B2 low = 4 ticks
  end
  always @(posedge clk) begin
    cover (m_pc && !c && m_n == 10 && !m_rx && d);                    // a complete TX frame
    cover (m_pc && !c && m_n == 10 && m_rx && !d);                    // a complete RX frame + ACK
    cover (!m_pc && c && m_n == 11 && m_rx);                          // RX frame ends (CLK released)
  end
endmodule
