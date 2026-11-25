// PS/2 device, both directions, with a HOST THAT INHIBITS: firmware/ps2_device_bidir.pe on the real pe_core.v.
// Same scope and DATA environment as fw_ps2_device_bidir.sv (run=1, clkdiv=0, RX FIFO never full; host
// DATA free except inside device->host frames), plus: the host may pull CLK low (inhibit) at any tick
// while no frame is in progress (monitor m_n == 0), for any length, and lets go inside a frame.
// h = host is pulling CLK low this tick; m_ia = ticks the inhibit had already lasted before this tick.
// Ticks are pe_core ticks (10 us); the 2-flop pad synchronizer in project.v adds 2 clk (~42 ns), not a tick.
// Claims (prove task, unbounded k-induction):
//   B0-B5 as fw_ps2_device_bidir.sv: host inhibits never break the frame shape, ACK or open-drain rules
//   I2 the device starts a device->host frame (first CLK fall) into an inhibit only if that inhibit is
//      at most 4 ticks old counting the fall tick, i.e. it began in the 3 ticks after the device's last
//      CLK check or in the fall tick itself. Any older inhibit is honoured: the device waits.
//   I3 same for a host->device frame after a request-to-send: at most 6 ticks (began within 5 ticks
//      after the check, or in the fall tick)
//   I4 the start bit (DATA low) appears under an inhibit only if it is at most 2 ticks old
// Expected FAILURES (tasks cex_tx / cex_rx, `expect fail`): I1 "the device never pulls CLK low for a
// frame's first falling edge into an inhibit that began on an EARLIER tick" is FALSE; the counterexample
// traces are the documented gap. (An inhibit starting in the very tick the device pulls CLK low is a
// race no firmware can see, so I1 excludes it.) Covers show the bounds 4 / 6 / 2 are reached (tight),
// and that after a long inhibit the device still sends once CLK is released.
`default_nettype none
module fw_ps2_device_bidir_inhibit (input wire clk, rst_n, run, soft_rst, input wire [15:0] clkdiv,
  input wire tx_we, input wire [7:0] tx_wdata, input wire rx_re, input wire [7:0] pins_in, input wire h_req);
`include "fw_common.vh"
  wire c = !poe[6], d = !poe[7];          // what the DEVICE drives (monitor), as in fw_ps2_device_bidir.sv
  reg m_pc, m_pd, m_par, m_rx; reg [2:0] m_t; reg [1:0] m_sd; reg [3:0] m_n;
  reg h, m_long; reg [2:0] m_ia;
  always @(*) begin
    assume (run && clkdiv == 0 && !rxf);
    assume (pins_in[6] == !(poe[6] || h));                 // CLK line: low if the device OR the host pulls
    if (poe[7]) assume (!pins_in[7]);
    if (m_n >= 1 && !m_rx && !poe[7]) assume (pins_in[7]);  // host silent on DATA inside TX frames
  end
  // host inhibit: free outside frames, released inside; not reset by the device (rst_n starts it idle)
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin h <= 0; m_ia <= 0; m_long <= 0; end
    else begin
      h <= (m_n == 0) ? h_req : 1'b0; m_ia <= h ? (m_ia == 7 ? 3'd7 : m_ia + 1'b1) : 3'd0;
      if (h && m_ia == 7) m_long <= 1;                     // cover bookkeeping only (no assertion uses it)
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
`include "ps2_device_bidir_inh_xinv.vh"
  wire first_fall = m_pc && !c && m_n == 0;               // the device starts driving CLK: frame starts
  wire start_bit = m_pd && !d && m_n == 0 && c;          // device pulls DATA low before any clock
  wire [3:0] age = m_ia + 1'b1;                          // inhibit length including this tick
  always @(*) if (rst_n) begin
`ifdef CEX_TX
    if (first_fall && !d) assert (!(h && m_ia != 0));                // I1 (TX): EXPECTED TO FAIL
`elsif CEX_RX
    if (first_fall && d) assert (!(h && m_ia != 0));                 // I1 (RX): EXPECTED TO FAIL
`else
    assert (f_inv);                                                   // B0 generated invariant
    assert (!halted && poe[5:0] == 0 && !pout[6] && !pout[7]);        // B5
    if (d != m_pd) assert (c && m_pc && m_t >= 1);                    // B3
    if (m_rx && m_n >= 1 && m_n <= 9) assert (d);                     // B4
    if (m_rx && m_n == 11) assert (!d);                               // B4
    if (m_pc && !c) begin
      if (!m_rx || m_n == 0) assert (m_sd >= 1);                      // B3
      if (m_n >= 1 && m_n <= 10) assert (m_t == 3);                   // B2
      if (!m_rx && m_n == 9) assert (m_par ^ d);                      // B1
      if (!m_rx && m_n == 10) assert (d);                             // B1
      if (m_rx && m_n == 10) assert (!d);                             // B4
    end
    if (!m_pc && c && m_n >= 1 && m_n <= 11) assert (m_t == 3);       // B2
    if (first_fall && !d && h) assert (age <= 4);                     // I2
    if (first_fall && d && h) assert (age <= 6);                      // I3
    if (start_bit && h) assert (age <= 2);                            // I4
`endif
  end
  always @(posedge clk) if (rst_n) begin
    cover (first_fall && !d && h && age == 4);                        // I2 bound reached
    cover (first_fall && d && h && age == 6);                         // I3 bound reached
    cover (start_bit && h && age == 2);                               // I4 bound reached
    cover (first_fall && !d && h && age == 2);                        // I1 gap, shortest pre-existing inhibit
    cover (first_fall && !d && !h && m_long && !soft_rst);            // after an 8+ tick inhibit the device sends
  end
endmodule
