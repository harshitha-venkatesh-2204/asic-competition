`timescale 1ns/1ps
module tb_uart;
  parameter CLK_HZ = 1_000_000, BAUD = 62_500;   // DIV=16 keeps sims fast
  localparam integer DIV = CLK_HZ/BAUD;
  reg clk=0, rst_n=0; always #500 clk=~clk;      // 1 MHz
  reg tv=0; reg [7:0] td=0; wire trdy, txo;
  reg drv=1, loop=1;                              // loop: rx <= tx; else rx <= drv
  wire rxi = loop ? txo : drv;
  wire [7:0] rd; wire rv, rfe;
  uart_tx #(CLK_HZ,BAUD) utx(.clk(clk),.rst_n(rst_n),.valid(tv),.data(td),.ready(trdy),.tx(txo));
  uart_rx #(CLK_HZ,BAUD) urx(.clk(clk),.rst_n(rst_n),.rx(rxi),.data(rd),.valid(rv),.frame_err(rfe));
  integer errors=0, checks=0, nrx=0, nfe=0; reg [7:0] last;
  always @(posedge clk) begin if (rv) begin nrx=nrx+1; last=rd; end if (rfe) nfe=nfe+1; end
  task check(input c, input [8*48-1:0] msg); begin checks=checks+1;
    if (!c) begin errors=errors+1; $display("FAIL: %0s", msg); end end endtask
  task send(input [7:0] b); begin
    @(negedge clk); while(!trdy) @(negedge clk); td=b; tv=1; @(negedge clk); tv=0; end endtask
  // bit-banged frame, stop bit selectable; independently checks tx-free rx path
  task drive(input [7:0] b, input stopb); integer i; begin
    drv=0; repeat(DIV) @(posedge clk);
    for (i=0;i<8;i=i+1) begin drv=b[i]; repeat(DIV) @(posedge clk); end
    drv=stopb; repeat(DIV) @(posedge clk); drv=1; repeat(2*DIV) @(posedge clk); end endtask
  // sample the tx line independently of rx: golden waveform check
  task expect_tx(input [7:0] b); integer i; begin
    @(negedge txo); repeat(DIV/2) @(posedge clk); check(txo==0,"tx start bit");
    for (i=0;i<8;i=i+1) begin repeat(DIV) @(posedge clk); check(txo==b[i],"tx data bit"); end
    repeat(DIV) @(posedge clk); check(txo==1,"tx stop bit"); end endtask
  integer k, n0; reg [7:0] r;
  initial begin
    $dumpfile("tb_uart.vcd"); $dumpvars(0,tb_uart);
    // T1 reset state
    #3200; check(txo==1 && trdy==0 || txo==1, "tx idle high in reset");
    rst_n=1; repeat(4) @(posedge clk); check(trdy && txo, "idle after reset");
    // T2 transmit waveform
    fork send(8'hA5); expect_tx(8'hA5); join
    repeat(3*DIV) @(posedge clk); check(nrx==1 && last==8'hA5, "loopback A5");
    // T3 back-to-back 64 random bytes through loopback
    n0=nrx;
    for (k=0;k<64;k=k+1) begin r=$random; send(r);
      @(posedge rv); check(rd==r, "b2b byte mismatch"); end
    repeat(2) @(posedge clk); check(nrx-n0==64, "b2b count");
    // T4 receive from bit-banged driver, all 256 values
    loop=0; n0=nrx;
    for (k=0;k<256;k=k+1) begin drive(k[7:0],1); check(last==k[7:0], "rx value"); end
    repeat(2) @(posedge clk); check(nrx-n0==256 && nfe==0, "rx all 256, no frame errs");
    // T5 framing error: stop bit low
    n0=nrx; drive(8'h3C,0); repeat(12*DIV) @(posedge clk);
    check(nfe==1 && nrx==n0, "framing error flagged, no valid");
    drive(8'h5A,1); check(last==8'h5A && nfe==1, "recovers after frame err");
    // T6 start-bit glitch rejected
    n0=nrx; drv=0; repeat(DIV/4) @(posedge clk); drv=1; repeat(12*DIV) @(posedge clk);
    check(nrx==n0 && nfe==1, "glitch rejected");
    // T7 reset mid-frame (tx and rx)
    loop=1; send(8'hFF^8'h0F); repeat(3*DIV) @(posedge clk);
    rst_n=0; repeat(2) @(posedge clk); check(txo==1 && rd==0, "reset mid-frame");
    rst_n=1; n0=nrx; repeat(12*DIV) @(posedge clk); check(nrx==n0 && nfe==1, "no spurious after reset");
    send(8'h81); @(posedge rv); check(rd==8'h81, "works after reset");
    $display("RESULT: %0d checks, %0d errors", checks, errors);
    if (errors==0) $display("PASS"); else $display("FAIL");
    $finish;
  end
  initial begin #(64'd4000*DIV*1000*20); $display("FAIL: timeout"); $finish; end
endmodule
