/*
 * Copyright (c) 2026 Harshitha Venkatesh
 * SPDX-License-Identifier: Apache-2.0
 */
`default_nettype none
// Programmable protocol-engine core: a tiny bit-banging CPU.
// 16-bit instruction: [15:13] op | [12:9] delay (extra ticks) | [8:0] arg
//  op0 JMP  arg[8:6]=cond arg[5:0]=addr
//        cond 0 always, 1 X==0, 2 X!=0 (then X--), 3 Y==0, 4 Y!=0 (then Y--),
//             5 last-sampled bit==1, 6 TX fifo empty, 7 TX fifo not empty
//  op1 WAIT arg[8]=level arg[2:0]=pin        stall until pin==level, latches LB
//  op2 IN   arg[3]=msb_first arg[2:0]=pin    shift pin into ISR, latches LB
//  op3 OUT  arg[4]=open_drain arg[3]=msb_first arg[2:0]=pin   shift OSR bit to pin
//  op4 SET  arg[8:7]=dest: 0 PIN(out[pin]=arg[3]) 1 OE(oe[pin]=arg[3]) 2 X=arg[6:0] 3 Y=arg[6:0]
//  op5 MISC arg[8:6]: 0 PULL (OSR<=TXFIFO, stalls) 1 PUSH (RXFIFO<=ISR, stalls)
//                     2 FLAG<=arg[0]  3 NOP  4 X<=OSR  5 Y<=OSR  6 ISR<=0  7 OSR<=ISR
//  op6 NOP  op7 HALT (stops until restarted by host)
// The core advances only on prescaler ticks: tick every (clkdiv+1) clocks.
module pe_core #(parameter AW = 6) (
  input  wire        clk, rst_n,
  input  wire        run,          // 0 = hold (state kept)
  input  wire        soft_rst,     // reset PC/registers/pins/FIFOs
  input  wire [15:0] clkdiv,
  input  wire        imem_we, input wire [AW-1:0] imem_waddr, input wire [15:0] imem_wdata,
  input  wire [AW-1:0] imem_raddr, output wire [15:0] imem_rdata,
  input  wire        tx_we,  input wire [7:0] tx_wdata, output wire tx_full, output wire tx_empty,
  input  wire        rx_re,  output wire [7:0] rx_rdata, output wire rx_empty, output wire rx_full,
  input  wire [7:0]  pins_in,
  output reg  [7:0]  pins_out, output reg [7:0] pins_oe,
  output reg         flag, output reg halted,
  output reg  [AW-1:0] pc,
  output wire        wait_stall    // stalled on a WAIT (pin level not reached): for the watchdog
`ifdef FORMAL
  // formal-only observation ports (not present in the synthesized design)
  , output wire [3:0] f_dly, output wire [7:0] f_x, output wire [7:0] f_y, output wire f_lb
`endif
);
  reg [15:0] imem [0:(1<<AW)-1];
`ifndef FW_HEX
  always @(posedge clk) if (imem_we) imem[imem_waddr] <= imem_wdata;
`endif
  assign imem_rdata = imem[imem_raddr];   // host read-back (load verification)

  reg [15:0] pcnt;
  // '>=' (not '==') so lowering clkdiv while running cannot strand pcnt above it
  // (found by formal property L1: with '==' the next tick could be 65536 clocks away)
  wire tick = run && !halted && (pcnt >= clkdiv);
  always @(posedge clk or negedge rst_n)
    if (!rst_n) pcnt <= 0;
    else if (soft_rst || !run || pcnt >= clkdiv) pcnt <= 0;
    else pcnt <= pcnt + 1'b1;

  reg [3:0] dly; reg [7:0] x, y, osr, isr; reg lb;
  wire [15:0] ins = imem[pc];
  wire [2:0] op = ins[15:13];
  wire [3:0] idly = ins[12:9];
  wire [8:0] arg = ins[8:0];
  wire [2:0] pin = arg[2:0];
  wire pinv = pins_in[pin];

  wire [7:0] txd; wire tx_re_core = tick && dly == 0 && op == 3'd5 && arg[8:6] == 3'd0 && !tx_empty;
  wire rx_we_core = tick && dly == 0 && op == 3'd5 && arg[8:6] == 3'd1 && !rx_full;
  pe_fifo txf(.clk(clk), .rst_n(rst_n), .clr(soft_rst), .we(tx_we), .wdata(tx_wdata),
              .re(tx_re_core), .rdata(txd), .empty(tx_empty), .full(tx_full));
  pe_fifo rxf(.clk(clk), .rst_n(rst_n), .clr(soft_rst), .we(rx_we_core), .wdata(isr),
              .re(rx_re), .rdata(rx_rdata), .empty(rx_empty), .full(rx_full));

  reg take; reg stall;
  always @(*) begin
    take = 1'b0;
    case (arg[8:6])
      3'd0: take = 1'b1;
      3'd1: take = (x == 0);
      3'd2: take = (x != 0);
      3'd3: take = (y == 0);
      3'd4: take = (y != 0);
      3'd5: take = lb;
      3'd6: take = tx_empty;
      3'd7: take = !tx_empty;
    endcase
    stall = 1'b0;
    if (op == 3'd1 && pinv != arg[8]) stall = 1'b1;
    if (op == 3'd5 && arg[8:6] == 3'd0 && tx_empty) stall = 1'b1;
    if (op == 3'd5 && arg[8:6] == 3'd1 && rx_full) stall = 1'b1;
  end
  wire obit = arg[3] ? osr[7] : osr[0];
  assign wait_stall = run && !halted && op == 3'd1 && pinv != arg[8];

  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      pc <= 0; dly <= 0; x <= 0; y <= 0; osr <= 0; isr <= 0; lb <= 0;
      pins_out <= 0; pins_oe <= 0; flag <= 0; halted <= 0;
    end else if (soft_rst) begin
      pc <= 0; dly <= 0; x <= 0; y <= 0; osr <= 0; isr <= 0; lb <= 0;
      pins_out <= 0; pins_oe <= 0; flag <= 0; halted <= 0;
    end else if (tick) begin
      if (dly != 0) dly <= dly - 1'b1;
      else if (!stall) begin
        dly <= idly;
        pc  <= pc + 1'b1;
        case (op)
          3'd0: begin
            if (take) pc <= arg[AW-1:0];
            if (arg[8:6] == 3'd2 && x != 0) x <= x - 1'b1;
            if (arg[8:6] == 3'd4 && y != 0) y <= y - 1'b1;
          end
          3'd1: lb <= pinv;
          3'd2: begin
            lb <= pinv;
            isr <= arg[3] ? {isr[6:0], pinv} : {pinv, isr[7:1]};
          end
          3'd3: begin
            osr <= arg[3] ? {osr[6:0], 1'b0} : {1'b0, osr[7:1]};
            if (arg[4]) begin pins_out[pin] <= 1'b0; pins_oe[pin] <= ~obit; end
            else begin pins_out[pin] <= obit; pins_oe[pin] <= 1'b1; end
          end
          3'd4: case (arg[8:7])
            2'd0: pins_out[pin] <= arg[3];
            2'd1: pins_oe[pin]  <= arg[3];
            2'd2: x <= {1'b0, arg[6:0]};
            2'd3: y <= {1'b0, arg[6:0]};
          endcase
          3'd5: case (arg[8:6])
            3'd0: osr <= txd;
            3'd2: flag <= arg[0];
            3'd4: x <= osr;
            3'd5: y <= osr;
            3'd6: isr <= 0;
            3'd7: osr <= isr;
            default: ;
          endcase
          3'd7: begin halted <= 1'b1; pc <= pc; end
          default: ;
        endcase
      end
    end

`ifdef FORMAL
  assign f_dly = dly; assign f_x = x; assign f_y = y; assign f_lb = lb;
  // ---- formal properties (SymbiYosys, see formal/core.sby and formal/fw_*.sby)
  reg f_past_valid = 1'b0;
  always @(posedge clk) f_past_valid <= 1'b1;
  initial assume (!rst_n);
`ifdef FW_HEX
  // firmware-level proofs: imem holds a fixed program, the host never rewrites it
  initial $readmemh(`FW_HEX, imem);
  always @(*) assume (!imem_we);
`endif
  reg f_prst = 1'b0;
  always @(posedge clk) f_prst <= rst_n;
  wire f_live = f_past_valid && rst_n && f_prst;
  always @(posedge clk) if (f_live) begin
    // R1 reset safety: one clock after a soft reset every pin is released (high-Z),
    // all state is cleared and the core is not halted
    if ($past(soft_rst)) begin
      assert (pins_oe == 0 && pins_out == 0 && pc == 0 && dly == 0 && !halted && !flag);
      assert (x == 0 && y == 0 && osr == 0 && isr == 0 && !lb);
    end
    // R2 architectural state only changes on a prescaler tick (or soft reset)
    if (!$past(tick) && !$past(soft_rst))
      assert ($stable(pc) && $stable(dly) && $stable(x) && $stable(y) && $stable(osr) &&
              $stable(isr) && $stable(pins_out) && $stable(pins_oe) && $stable(halted) && $stable(flag));
    // R3 HALT is final until soft reset: halted core holds pc and pins
    if ($past(halted) && !$past(soft_rst))
      assert (halted && $stable(pc) && $stable(pins_out) && $stable(pins_oe));
    // R4 at most one pin changes per instruction (no glitches on other pins)
    if (!$past(soft_rst)) begin
      assert ((((pins_out ^ $past(pins_out)) | (pins_oe ^ $past(pins_oe))) &
              (((pins_out ^ $past(pins_out)) | (pins_oe ^ $past(pins_oe))) - 8'd1)) == 0);
    end
    // R5 a stall is only ever caused by the outside world (WAIT pin, empty TX, full RX)
    if ($past(tick) && $past(dly) == 0 && $stable(pc) && !$past(soft_rst) && !halted && $past(op) != 3'd0)
      assert (($past(op) == 3'd1 && $past(pinv) != $past(arg[8])) ||
              ($past(op) == 3'd5 && $past(arg[8:6]) == 3'd0 && $past(tx_empty)) ||
              ($past(op) == 3'd5 && $past(arg[8:6]) == 3'd1 && $past(rx_full)));
  end
  // L1 bounded liveness (no deadlock in the engine itself): while running and not
  // halted, a tick happens at least every clkdiv+1 clocks, even if the host changes
  // clkdiv on the fly.
  reg [16:0] f_since = 0;
  reg [15:0] f_div_max = 0;   // largest divider value seen since the last tick
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin f_since <= 0; f_div_max <= 0; end
    else if (tick || !run || halted || soft_rst) begin f_since <= 0; f_div_max <= clkdiv; end
    else begin
      f_since <= f_since + 1'b1;
      if (clkdiv > f_div_max) f_div_max <= clkdiv;
    end
  always @(*) if (rst_n && run && !halted) begin
    assert (f_since <= {1'b0, f_div_max});
    assert ({1'b0, pcnt} == f_since);          // helper invariant for k-induction
  end
  always @(posedge clk) begin
`ifndef FW_HEX   // stand-alone core proof only: fixed firmware never halts (proven) and may never WAIT;
    cover (halted);                                       // the firmware harnesses carry their own covers
    cover (f_live && $past(op) == 3'd1 && $past(tick) && $stable(pc));
`endif
  end
`endif
endmodule
