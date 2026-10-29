`timescale 1ns/1ps
// UART receiver, 8N1, 2-FF synchronizer, mid-bit sampling, framing-error flag.
module uart_rx #(parameter CLK_HZ=50_000_000, parameter BAUD=115_200) (
  input  wire       clk, rst_n, rx,
  output reg  [7:0] data,
  output reg        valid,      // 1-cycle pulse, good stop bit
  output reg        frame_err   // 1-cycle pulse, stop bit was 0
);
  localparam integer DIV = CLK_HZ / BAUD;
  localparam integer W = $clog2(DIV+1);
  /* verilator lint_off WIDTHTRUNC */
  localparam [W-1:0] LAST = DIV-1, HALF = DIV/2-1;
  /* verilator lint_on WIDTHTRUNC */
  localparam IDLE=0, START=1, DATA=2, STOP=3;
  reg [1:0] st; reg [W-1:0] cnt; reg [2:0] bitn; reg [7:0] sh;
  reg s0, s1;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin s0<=1; s1<=1; end else begin s0<=rx; s1<=s0; end
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin st<=IDLE; cnt<=0; bitn<=0; sh<=0; data<=0; valid<=0; frame_err<=0; end
    else begin
      valid<=0; frame_err<=0;
      case (st)
        IDLE:  if (!s1) begin st<=START; cnt<=0; end
        START: if (cnt == HALF) begin
                 cnt<=0; st <= s1 ? IDLE : DATA; bitn<=0;   // glitch rejection
               end else cnt<=cnt+1;
        DATA:  if (cnt == LAST) begin
                 cnt<=0; sh <= {s1, sh[7:1]};
                 if (bitn==7) st<=STOP; else bitn<=bitn+1;
               end else cnt<=cnt+1;
        STOP:  if (cnt == LAST) begin
                 cnt<=0; st<=IDLE; data<=sh;
                 if (s1) valid<=1; else frame_err<=1;
               end else cnt<=cnt+1;
      endcase
    end
endmodule
