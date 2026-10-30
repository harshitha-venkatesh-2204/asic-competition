// SPI master protocol proof for firmware/spi_mode<MODE>.pe (SCK=2 MOSI=3 MISO=4 CS=5).
// Scope: run=1, clkdiv=0; host data, FIFO levels, MISO, soft_rst, rst_n free.
// Claims: S1 only SCK/MOSI/CS driven, never halts; S2 CS only changes with SCK idle;
// S3 SCK idle while CS high; S4 every CS-low frame has exactly 8 leading SCK edges;
// S5 MOSI changes only in the correct phase (CPHA=0: SCK idle, CPHA=1: SCK active).
`default_nettype none
module fw_spi (input wire clk, rst_n, run, soft_rst, input wire [15:0] clkdiv,
  input wire tx_we, input wire [7:0] tx_wdata, input wire rx_re, input wire [7:0] pins_in);
  localparam CPOL = `MODE >> 1, CPHA = `MODE & 1;
`include "fw_common.vh"
  always @(*) assume (run && clkdiv == 0);
  wire cs  = poe[5] ? pout[5] : 1'b1;      // released CS = pulled high
  wire sck = poe[2] ? pout[2] : CPOL[0];
  wire mosi = pout[3];
  reg [3:0] m_cnt; reg m_pcs, m_psck, m_pmosi;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin m_cnt <= 0; m_pcs <= 1; m_psck <= CPOL[0]; m_pmosi <= 0; end
    else if (soft_rst) begin m_cnt <= 0; m_pcs <= 1; m_psck <= CPOL[0]; m_pmosi <= 0; end
    else begin
      m_pcs <= cs; m_psck <= sck; m_pmosi <= mosi;
      if (m_pcs && !cs) m_cnt <= 0;
      else if (!cs && m_psck == CPOL[0] && sck != CPOL[0] && m_cnt != 15) m_cnt <= m_cnt + 1;
    end
`include `XINV
  always @(*) if (rst_n) begin
    assert (f_inv);
    assert (!halted && (poe & 8'hD3) == 0);                                  // S1
    if (cs != m_pcs) assert (sck == CPOL[0] && m_psck == CPOL[0]);          // S2
    if (cs) assert (sck == CPOL[0]);                                         // S3
    if (cs && !m_pcs) assert (m_cnt == 8);                                   // S4
    if (!cs && !m_pcs && mosi != m_pmosi) assert (sck == (CPHA ? !CPOL[0] : CPOL[0])); // S5
  end
  always @(posedge clk) cover (cs && !m_pcs && m_cnt == 8);
endmodule
