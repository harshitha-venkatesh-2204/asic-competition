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
//  op6 CHK  arg[8:7] sub, arg[6]=level, arg[5:3]=code (0 = test only, never a violation), arg[2:0]=pin
//        sub0 NOP
//        sub1 EXPECT  lb<=pin; violation(code) if pin != level
//        sub2 WITHIN  wait for pin==level with a Y-tick budget: each stalled tick Y--; if Y==0 and
//                     pin != level -> violation(code) and continue (lb<=pin)
//        sub3 arg[6]=0: VIOL  unconditional violation, code = arg[5:0]
//             arg[6]=1: FUZZ  fault probability P = arg[3:0]/16, kind K = arg[5:4]:
//                       K0 FLIP   OUT bit inverted (OUT only)
//                       K1 FLIPX  OUT bit or SET-pin value inverted (corrupts start/stop bits)
//                       K2 DROP   OUT releases the pin instead of driving (dropped ACK / bit)
//                       K3 GLITCH OUT / SET-pin drives the inverted value for one tick, then the
//                                 correct one (a 1-tick glitch, or a 1-tick edge-timing shift)
//  op7 HALT (stops until restarted by host)
// Violations: the first one latches {code, pc, timestamp} (timestamp = ticks since soft reset);
// every one bumps a saturating 8-bit counter. Cleared by viol_clr or soft reset.
// Fuzzer: a 16-bit Galois LFSR (reloaded from `seed` on soft reset) advances once per fuzzable
// pin write (OUT; plus SET pin for K1/K3) while P != 0; the write is corrupted when lfsr[3:0] < P.
// fz_cnt counts corrupted writes (wraps at 2^16).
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
  input  wire        viol_clr, input wire [15:0] seed,
  output reg         viol_valid, output reg [5:0] viol_code, output reg [AW-1:0] viol_pc,
  output reg  [15:0] viol_ts, output reg [7:0] viol_cnt, output reg [15:0] fz_cnt,
  output wire        wait_stall    // stalled on a WAIT (pin level not reached): for the watchdog
`ifdef FORMAL
  // formal-only observation ports (not present in the synthesized design)
  , output wire [3:0] f_dly, output wire [7:0] f_x, output wire [7:0] f_y, output wire f_lb, output wire f_fz
`endif
`ifdef MITER
  // P=0 equivalence miter only: instruction word supplied by the miter (one shared program)
  , input wire [15:0] m_ins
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
  // 2026-12-13: CRC-15 (CAN, x^15+x^14+x^10+x^8+x^7+x^4+x^3+1 = 0x4599) fed by every IN/OUT bit while
  // enabled; optional CAN destuff mode skips the bit after five equal bits. FAR picks the page of the next JMP.
  reg [14:0] crc; reg crc_en, crc_ds, crc_last; reg [2:0] crc_run; reg far_v, far_p;
`ifdef MITER
  wire [15:0] ins = m_ins;
`else
  wire [15:0] ins = imem[pc];
`endif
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

  wire chk = op == 3'd6; wire [1:0] csub = arg[8:7]; wire [2:0] ccode = arg[5:3];
  wire within_wait = chk && csub == 2'd2 && pinv != arg[6] && y != 0;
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
    if (within_wait) stall = 1'b1;
  end
  // ---- checker / fuzzer decode
  wire exec = tick && dly == 0 && !stall;
  wire viol_ev = exec && chk && (
      (csub == 2'd1 && ccode != 0 && pinv != arg[6]) ||
      (csub == 2'd2 && ccode != 0 && pinv != arg[6]) ||   // stall cleared => y==0 timeout
      (csub == 2'd3 && !arg[6]));
  wire [5:0] vcode = csub == 2'd3 ? arg[5:0] : {3'b000, ccode};
  reg [3:0] fz_p; reg [1:0] fz_k; reg [15:0] lfsr, ts;
  reg gl_pend, gl_out, gl_oe; reg [2:0] gl_pin;
  wire [15:0] seed_nz = seed == 0 ? 16'h0001 : seed;
`ifdef NOFUZZ
  wire fz_hit = 1'b0;     // reference copy for the P=0 equivalence miter (formal/fuzz_p0.sby)
`else
  wire fz_hit = fz_p != 0 && lfsr[3:0] < fz_p;
`endif
  wire obit_n = arg[3] ? osr[7] : osr[0];
  wire out_ex = exec && op == 3'd3;
  wire crc_feed = crc_en && exec && (op == 3'd2 || op == 3'd3);
  wire crc_bit  = op == 3'd2 ? pinv : obit_n;
  wire crc_stuff = crc_ds && crc_run == 3'd5;           // this bit is a CAN stuff bit: not in the CRC
  wire crc_nxt = crc_bit ^ crc[14];
  wire [14:0] crc_upd = {crc[13:0], 1'b0} ^ (crc_nxt ? 15'h4599 : 15'h0000);
  wire misc3 = op == 3'd5 && arg[8:6] == 3'd3;
  wire [AW-1:0] jtarget, pc_inc;
  generate if (AW > 6) begin : g_page
    assign jtarget = {far_v ? {(AW-6){far_p}} : pc[AW-1:6], arg[5:0]};
    assign pc_inc = {pc[AW-1:6], pc[5:0] + 6'd1};   // wraps inside the 64-word page, as the 64-word core did
  end else begin : g_nopage
    assign jtarget = arg[AW-1:0];
    assign pc_inc = pc + 1'b1;
  end endgenerate
  wire set_ex = exec && op == 3'd4 && arg[8:7] == 2'd0;
  wire fz_ev = fz_p != 0 && (out_ex || (set_ex && fz_k[0]));       // fuzzable write executes
  wire fz_flip = fz_hit && (fz_k == 2'd0 || fz_k == 2'd1);
  wire fz_drop = fz_hit && fz_k == 2'd2;
  wire fz_gl = fz_hit && fz_k == 2'd3;
  wire obit = obit_n ^ (fz_flip | fz_gl);
  wire sbit = arg[3] ^ (fz_hit && fz_k[0]);                     // SET pin: K1 FLIPX, K3 GLITCH only
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      viol_valid <= 0; viol_code <= 0; viol_pc <= 0; viol_ts <= 0; viol_cnt <= 0;
      fz_p <= 0; fz_k <= 0; lfsr <= 16'hACE1; fz_cnt <= 0; ts <= 0;
    end else if (soft_rst) begin
      viol_valid <= 0; viol_code <= 0; viol_pc <= 0; viol_ts <= 0; viol_cnt <= 0;
      fz_p <= 0; fz_k <= 0; lfsr <= seed_nz; fz_cnt <= 0; ts <= 0;
    end else begin
      if (tick) ts <= ts + 1'b1;
      if (viol_clr) begin viol_valid <= 0; viol_cnt <= 0; end
      else if (viol_ev) begin
        if (!viol_valid) begin viol_valid <= 1; viol_code <= vcode; viol_pc <= pc; viol_ts <= ts; end
        if (viol_cnt != 8'hff) viol_cnt <= viol_cnt + 1'b1;
      end
      if (exec && chk && csub == 2'd3 && arg[6]) begin fz_p <= arg[3:0]; fz_k <= arg[5:4]; end
      if (fz_ev) begin
        lfsr <= {1'b0, lfsr[15:1]} ^ (lfsr[0] ? 16'hB400 : 16'h0000);
        if (fz_hit) fz_cnt <= fz_cnt + 1'b1;
      end
    end
  assign wait_stall = run && !halted && op == 3'd1 && pinv != arg[8];

  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      pc <= 0; dly <= 0; x <= 0; y <= 0; osr <= 0; isr <= 0; lb <= 0;
      pins_out <= 0; pins_oe <= 0; flag <= 0; halted <= 0;
      gl_pend <= 0; gl_out <= 0; gl_oe <= 0; gl_pin <= 0;
      crc <= 0; crc_en <= 0; crc_ds <= 0; crc_last <= 0; crc_run <= 0; far_v <= 0; far_p <= 0;
    end else if (soft_rst) begin
      pc <= 0; dly <= 0; x <= 0; y <= 0; osr <= 0; isr <= 0; lb <= 0;
      pins_out <= 0; pins_oe <= 0; flag <= 0; halted <= 0;
      gl_pend <= 0; gl_out <= 0; gl_oe <= 0; gl_pin <= 0;
      crc <= 0; crc_en <= 0; crc_ds <= 0; crc_last <= 0; crc_run <= 0; far_v <= 0; far_p <= 0;
    end else if (tick) begin
      // GLITCH: one tick after a glitched write, restore the value the program asked for
      // (a write by the instruction executing this tick takes precedence: it comes later)
      if (gl_pend) begin pins_out[gl_pin] <= gl_out; pins_oe[gl_pin] <= gl_oe; gl_pend <= 1'b0; end
      if (dly != 0) dly <= dly - 1'b1;
      else if (within_wait) y <= y - 1'b1;
      else if (!stall) begin
        dly <= idly;
        pc  <= pc_inc;
        if (crc_feed) begin
          if (crc_stuff) begin crc_run <= 3'd1; crc_last <= crc_bit; end
          else begin
            crc <= crc_upd;
            crc_run <= (crc_bit == crc_last && crc_run != 3'd0) ? crc_run + 3'd1 : 3'd1;
            crc_last <= crc_bit;
          end
        end
        if (op == 3'd0) far_v <= 1'b0;
        if (misc3) case (arg[5:4])
          2'd1: begin
            if (arg[0]) begin crc <= 0; crc_run <= 0; crc_last <= 0; end
            crc_en <= arg[1]; crc_ds <= arg[2];
          end
          2'd2: if (arg[1]) lb <= (crc == 15'd0); else isr <= arg[0] ? crc[7:0] : {1'b0, crc[14:8]};
          2'd3: begin far_v <= 1'b1; far_p <= arg[0]; end
          default: ;
        endcase
        case (op)
          3'd0: begin
            if (take) pc <= jtarget;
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
            if (fz_drop) begin pins_out[pin] <= 1'b0; pins_oe[pin] <= 1'b0; end
            else if (arg[4]) begin pins_out[pin] <= 1'b0; pins_oe[pin] <= ~obit; end
            else begin pins_out[pin] <= obit; pins_oe[pin] <= 1'b1; end
            if (fz_gl) begin
              gl_pend <= 1'b1; gl_pin <= pin;
              gl_out <= arg[4] ? 1'b0 : obit_n; gl_oe <= arg[4] ? ~obit_n : 1'b1;
            end
          end
          3'd4: case (arg[8:7])
            2'd0: begin
              pins_out[pin] <= sbit;
              if (fz_gl) begin gl_pend <= 1'b1; gl_pin <= pin; gl_out <= arg[3]; gl_oe <= pins_oe[pin]; end
            end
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
          3'd6: if (csub == 2'd1 || csub == 2'd2) lb <= pinv;
          3'd7: begin halted <= 1'b1; pc <= pc; end
          // verilator coverage_off
          default: ;   // unreachable: all eight opcodes are listed
          // verilator coverage_on
        endcase
      end
    end

`ifdef FORMAL
  assign f_dly = dly; assign f_x = x; assign f_y = y; assign f_lb = lb; assign f_fz = fz_p != 0 || gl_pend;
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
    if (!$past(soft_rst) && !$past(gl_pend)) begin   // (a GLITCH restore may coincide with one write)
      assert ((((pins_out ^ $past(pins_out)) | (pins_oe ^ $past(pins_oe))) &
              (((pins_out ^ $past(pins_out)) | (pins_oe ^ $past(pins_oe))) - 8'd1)) == 0);
    end
    // R5 a stall is only ever caused by the outside world (WAIT pin, empty TX, full RX)
    if ($past(tick) && $past(dly) == 0 && $stable(pc) && !$past(soft_rst) && !halted && $past(op) != 3'd0)
      assert ($past(within_wait) || ($past(op) == 3'd1 && $past(pinv) != $past(arg[8])) ||
              ($past(op) == 3'd5 && $past(arg[8:6]) == 3'd0 && $past(tx_empty)) ||
              ($past(op) == 3'd5 && $past(arg[8:6]) == 3'd1 && $past(rx_full)));
    // ( WITHIN's stall is bounded: Y strictly decreases each stalled tick, see C4 )
    // ---- Direction 1/2: checker + fuzzer (C1..C4, F1, F2); failing check re-decoded from ins bits
    if (!$past(soft_rst) && !$past(viol_clr)) begin
      // C1 soundness: the latch / counter only move after an executed failing check
      if ((viol_valid && !$past(viol_valid)) || viol_cnt != $past(viol_cnt))
        assert ($past(f_fail));
      // C2 completeness: every executed failing check is latched and counted (saturating)
      if ($past(f_fail))
        assert (viol_valid && (viol_cnt == $past(viol_cnt) + 8'd1 || $past(viol_cnt) == 8'hff));
      // C3 first violation wins: code/pc/timestamp frozen once latched; on latching they match the check
      if ($past(viol_valid))
        assert ($stable(viol_code) && $stable(viol_pc) && $stable(viol_ts));
      if (viol_valid && !$past(viol_valid))
        assert (viol_pc == $past(pc) && viol_code == ($past(ins[8:7]) == 2'd3 ? $past(ins[5:0]) : {3'b000, $past(ins[5:3])}));
    end
    if ($past(viol_clr) && !$past(soft_rst)) assert (!viol_valid && viol_cnt == 0);
    // C4 WITHIN: each stalled tick decrements Y by one (bounded wait)
    if ($past(within_wait) && $past(tick) && $past(dly) == 0 && !$past(soft_rst) && !$past(halted) && $past(run))
      assert (y == $past(y) - 8'd1 && $stable(pc));
    // F2 fz_cnt counts exactly the inverted OUT bits
    if (!$past(soft_rst))
      assert (fz_cnt == $past(fz_cnt) + {15'd0, $past(fz_ev) && $past(fz_hit)});
  end
  // F1 FUZZ P=0 is transparent
  always @(*) if (fz_p == 0) assert (obit == obit_n && sbit == arg[3] && !fz_drop && !fz_gl && !fz_ev);
  // F3 a pending GLITCH restore implies the fuzzer is armed (inductive strengthening)
  always @(*) if (rst_n && fz_p == 0) assert (!gl_pend);
  wire f_exec = tick && dly == 0 && !stall;
  wire f_fail = f_exec && ins[15:13] == 3'd6 && (
      (ins[8:7] == 2'd1 && ins[5:3] != 0 && pins_in[ins[2:0]] != ins[6]) ||
      (ins[8:7] == 2'd2 && ins[5:3] != 0 && pins_in[ins[2:0]] != ins[6]) ||
      (ins[8:7] == 2'd3 && !ins[6]));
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
