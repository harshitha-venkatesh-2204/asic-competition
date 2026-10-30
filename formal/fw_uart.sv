// UART TX 8E1 frame proof for firmware/uart_tx_8e1.pe.
// Scope: run=1, clkdiv=0 (1 tick per clock; by core property R2 a constant clkdiv only
// stretches time uniformly). Host data, FIFO levels, soft_rst and rst_n are free; TX
// reads back its own pad (pins_in[0] == pins_out[0] whenever driven, as on silicon).
// Claim: every frame seen on TX is start(0), 8 data bits, EVEN parity over those bits,
// stop(1), each exactly 8 ticks wide, with no glitches inside a bit.
`default_nettype none
module fw_uart (input wire clk, rst_n, run, soft_rst, input wire [15:0] clkdiv,
  input wire tx_we, input wire [7:0] tx_wdata, input wire rx_re, input wire [7:0] pins_in);
`include "fw_common.vh"
  always @(*) begin assume (run && clkdiv == 0); if (poe[0]) assume (pins_in[0] == pout[0]); end
  wire tx = pout[0];
  reg m_on, m_par, m_ptx; reg [6:0] m_t;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin m_on <= 0; m_t <= 0; m_par <= 0; m_ptx <= 0; end
    else if (soft_rst) begin m_on <= 0; m_t <= 0; m_par <= 0; m_ptx <= 0; end
    else begin
      m_ptx <= tx;
      if (!m_on) begin if (m_ptx && !tx) begin m_on <= 1; m_t <= 1; m_par <= 0; end end
      else begin
        if (m_t[2:0] == 4 && m_t >= 12 && m_t <= 68) m_par <= m_par ^ tx;
        if (m_t == 87) begin m_on <= 0; m_t <= 0; end else m_t <= m_t + 1;
      end
    end
`include "uart_tx_8e1_xinv.vh"
  always @(*) if (rst_n) begin
    assert (f_inv);                                   // U0 generated invariant
    assert (!halted && poe[7:1] == 0);                // U1 only TX driven, never halts
    if (m_on) begin
      assert (m_t[2:0] == 0 || tx == m_ptx);          // U2 no glitch inside a bit
      if (m_t == 4)  assert (!tx);                    // U3 start bit
      if (m_t == 76) assert (tx == m_par);            // U4 even parity
      if (m_t == 84) assert (tx);                     // U5 stop bit
    end
  end
  always @(posedge clk) begin cover (m_on && m_t == 84 && m_par); cover (m_on && m_t == 84 && !m_par); end
endmodule
