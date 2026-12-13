/*
 * Copyright (c) 2026 Harshitha Venkatesh
 * SPDX-License-Identifier: Apache-2.0
 */
`default_nettype none
/* verilator lint_off DECLFILENAME */
// Top level: protocol-emulator ASIC for Tiny Tapeout.
// Host talks SPI (mode 0, MSB first, HSCK <= clk/8) on ui_in[2:0]/uo_out[0].
// Commands (one per CS-low transaction):
//   0x80|a  hi lo     write instruction word a (0..63)
//   0x40|a  (read 2)  read back instruction word a: hi then lo (load verification)
//   0x01    hi lo     clock divider (tick every div+1 clocks)
//   0x02    c         control: bit0 run, bit1 soft reset, bit2 clear flag/WDT/violations,
//                     bit3 MONITOR mode (listen-only: every uio pin is forced to input, uio_oe=0)
//   0x0A    (read 2)  first violation: {valid,0,code[5:0]}, {00,pc[5:0]}
//   0x0B    (read 2)  first-violation timestamp (ticks since soft reset): hi, lo
//   0x0C    (read)    violation count (saturates at 255)
//   0x0D    (read 2)  fuzzer injected-fault count: hi, lo
//   0x0E    hi lo     fuzzer LFSR seed (takes effect at the next soft reset; 0 acts as 1)
//   0x03    d0 d1 ..  push bytes into TX FIFO (dropped if full)
//   0x04    (read)    pop one RX FIFO byte (0 if empty)
//   0x05    (read)    status {flag,halted,run,tx_full,tx_empty,rx_full,rx_empty,wdt}
//   0x06    (read)    USB {configured, address[6:0]}
//   0x07    (read)    USB last bRequest
//   0x08    (read)    USB good-packet counter
//   0x09    w         watchdog: if the core is stalled on one WAIT instruction (a pin never reaches
//                     its level, e.g. a stuck I2C bus) for (w+1)*256 clocks it is soft-reset (restarts at pc 0, pins released) and status
//                     bit0 (WDT) is set until cleared with control bit2. w=0 disables (default).
// The eight uio pins are the protocol pins driven/sampled by firmware.
// USB mode (ui_in[3]=1): uio[0]=D+, uio[1]=D-, uio[2]=1.5k pull-up drive are taken over by the
// hardware USB 1.1 device (usb_dev.v); ui_in[4]=1 selects low speed. Full speed needs clk=48 MHz.
module tt_um_harshitha_venkatesh_2204_protoemu (
    input  wire [7:0] ui_in, output wire [7:0] uo_out,
    input  wire [7:0] uio_in, output wire [7:0] uio_out, output wire [7:0] uio_oe,
    input  wire ena, input wire clk, input wire rst_n
);
  // --- synchronizers
  reg [2:0] s_sck, s_cs, s_mosi; reg [7:0] p0, p1; reg [1:0] s_usb, s_ls;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin s_sck <= 0; s_cs <= 3'b111; s_mosi <= 0; p0 <= 0; p1 <= 0; s_usb <= 0; s_ls <= 0; end
    else begin
      s_usb <= {s_usb[0], ui_in[3]}; s_ls <= {s_ls[0], ui_in[4]};
      s_sck <= {s_sck[1:0], ui_in[0]}; s_cs <= {s_cs[1:0], ui_in[1]};
      s_mosi <= {s_mosi[1:0], ui_in[2]}; p0 <= uio_in; p1 <= p0;
    end
  wire cs_act = !s_cs[1];
  wire sck_rise = s_sck[1] & !s_sck[2];
  wire sck_fall = !s_sck[1] & s_sck[2];

  // --- host SPI slave
  wire [6:0] usb_addr; wire usb_cfg; wire [7:0] usb_req, usb_pkts; wire udp, udm, uoe, upu;
  reg [2:0] bitc; reg [7:0] sh_in, sh_out; reg [7:0] cmd; reg [1:0] bytec;
  reg [7:0] hi; reg [15:0] clkdiv; reg run, flag_clr;
  reg soft_rst; reg imem_we; reg [5:0] imem_wa; reg [5:0] imem_ra; reg [7:0] lo_hold; reg [15:0] imem_wd;
  reg tx_we; reg [7:0] tx_wd; reg rx_re;
  wire [7:0] rx_rd; wire tx_full, tx_empty, rx_empty, rx_full, flag, halted; wire [5:0] pc; wire [15:0] imem_rd;
  reg [7:0] wdt_lim; reg wdt_r; reg mon; reg [15:0] seed;
  wire v_valid; wire [5:0] v_code, v_pc; wire [15:0] v_ts, fz_cnt; wire [7:0] v_cnt; wire wdt_fire;
  wire [7:0] status = {flag, halted, run, tx_full, tx_empty, rx_full, rx_empty, wdt_r};
  wire [7:0] byte_in = {sh_in[6:0], s_mosi[1]};
  reg miso; reg rb_pend;

  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      bitc <= 0; sh_in <= 0; sh_out <= 0; cmd <= 0; bytec <= 0; hi <= 0; clkdiv <= 0;
      run <= 0; flag_clr <= 0; soft_rst <= 0; imem_we <= 0; imem_wa <= 0; imem_wd <= 0; imem_ra <= 0; lo_hold <= 0;
      tx_we <= 0; tx_wd <= 0; rx_re <= 0; miso <= 0; rb_pend <= 0; wdt_lim <= 0; mon <= 0; seed <= 16'hACE1;
    end else begin
      rb_pend <= 0;
      if (rb_pend) begin sh_out <= imem_rd[15:8]; lo_hold <= imem_rd[7:0]; end
      soft_rst <= 0; imem_we <= 0; tx_we <= 0; rx_re <= 0; flag_clr <= 0;
      if (!cs_act) begin bitc <= 0; bytec <= 0; sh_out <= 0; miso <= 0; end
      else begin
        if (sck_fall) begin miso <= sh_out[7]; sh_out <= {sh_out[6:0], 1'b0}; end
        if (sck_rise) begin
          sh_in <= byte_in; bitc <= bitc + 1'b1;
          if (bitc == 3'd7) begin
            if (bytec != 2'd3) bytec <= bytec + 1'b1;
            if (bytec == 0) begin
              cmd <= byte_in;
              if (byte_in == 8'h04) begin sh_out <= rx_rd; rx_re <= 1; end
              else if (byte_in == 8'h05) sh_out <= status;
              else if (byte_in == 8'h06) sh_out <= {usb_cfg, usb_addr};
              else if (byte_in == 8'h07) sh_out <= usb_req;
              else if (byte_in == 8'h08) sh_out <= usb_pkts;
              else if (byte_in == 8'h0A) begin sh_out <= {v_valid, 1'b0, v_code}; lo_hold <= {2'b00, v_pc}; end
              else if (byte_in == 8'h0B) begin sh_out <= v_ts[15:8]; lo_hold <= v_ts[7:0]; end
              else if (byte_in == 8'h0C) sh_out <= v_cnt;
              else if (byte_in == 8'h0D) begin sh_out <= fz_cnt[15:8]; lo_hold <= fz_cnt[7:0]; end
              else if (byte_in[7:6] == 2'b01) begin imem_ra <= byte_in[5:0]; rb_pend <= 1; end
            end else if (cmd[7:6] == 2'b01 || cmd == 8'h0A || cmd == 8'h0B || cmd == 8'h0D) begin
              if (bytec == 1) sh_out <= lo_hold;
            end else if (cmd[7:6] == 2'b10) begin
              if (bytec == 1) hi <= byte_in;
              else if (bytec == 2) begin imem_we <= 1; imem_wa <= cmd[5:0]; imem_wd <= {hi, byte_in}; end
            end else case (cmd)
              8'h01: if (bytec == 1) hi <= byte_in; else if (bytec == 2) clkdiv <= {hi, byte_in};
              8'h02: if (bytec == 1) begin run <= byte_in[0]; soft_rst <= byte_in[1]; flag_clr <= byte_in[2]; mon <= byte_in[3]; end
              8'h03: begin tx_we <= 1; tx_wd <= byte_in; end
              8'h09: if (bytec == 1) wdt_lim <= byte_in;
              8'h0E: if (bytec == 1) hi <= byte_in; else if (bytec == 2) seed <= {hi, byte_in};
              default: ;
            endcase
          end
        end
      end
    end

  wire [7:0] pout, poe; wire core_flag; wire wstall;
  pe_core #(.AW(6)) core (
    .clk(clk), .rst_n(rst_n), .run(run), .soft_rst(soft_rst || wdt_fire), .clkdiv(clkdiv),
    .imem_we(imem_we), .imem_waddr(imem_wa), .imem_wdata(imem_wd),
    .imem_raddr(imem_ra), .imem_rdata(imem_rd),
    .tx_we(tx_we), .tx_wdata(tx_wd), .tx_full(tx_full), .tx_empty(tx_empty),
    .rx_re(rx_re), .rx_rdata(rx_rd), .rx_empty(rx_empty), .rx_full(rx_full),
    .pins_in(p1), .pins_out(pout), .pins_oe(poe), .flag(core_flag), .halted(halted), .pc(pc),
    .viol_clr(flag_clr), .seed(seed), .viol_valid(v_valid), .viol_code(v_code), .viol_pc(v_pc),
    .viol_ts(v_ts), .viol_cnt(v_cnt), .fz_cnt(fz_cnt),
    .wait_stall(wstall));
  // sticky flag visible to host, clearable
  reg flag_r;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) flag_r <= 0; else if (flag_clr || soft_rst) flag_r <= 0; else if (core_flag) flag_r <= 1;
  assign flag = flag_r;

  // --- watchdog: stalled on the same WAIT for (wdt_lim+1)*256 clocks -> core soft reset + sticky WDT bit
  reg [15:0] wdt_cnt; reg [5:0] wdt_pc;
  // >= (not ==): lowering the limit mid-stall below the elapsed count must still fire at once
  // (an == compare missed until the 16-bit counter wrapped; found by formal W2, see VERIFICATION.md)
  assign wdt_fire = wdt_cnt >= {wdt_lim, 8'hff} && wdt_lim != 0;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin wdt_cnt <= 0; wdt_pc <= 0; wdt_r <= 0; end
    else begin
      wdt_pc <= pc;
      if (!wstall || wdt_lim == 0 || pc != wdt_pc || soft_rst || wdt_fire) wdt_cnt <= 0;
      else wdt_cnt <= wdt_cnt + 16'd1;
      if (flag_clr || soft_rst) wdt_r <= 0; else if (wdt_fire) wdt_r <= 1;
    end

  // --- hardware USB 1.1 device (control endpoint 0)
  wire usb_en = s_usb[1];
  usb_dev usb (.clk(clk), .rst_n(rst_n), .en(usb_en), .ls(s_ls[1]), .dp_i(p1[0]), .dm_i(p1[1]),
               .dp_o(udp), .dm_o(udm), .d_oe(uoe), .pu_o(upu),
               .addr(usb_addr), .configured(usb_cfg), .last_req(usb_req), .pkts(usb_pkts));

  assign uio_out = usb_en ? {pout[7:3], upu, udm, udp} : pout;
  // MONITOR mode: a hard gate after every driver (engine and USB), so no firmware can drive a pin
  assign uio_oe  = mon ? 8'h00 : (usb_en ? {poe[7:3], 1'b1, uoe, uoe} : poe);
  assign uo_out  = {pc[2:0], halted, flag, tx_full, !rx_empty, miso};
  /* verilator coverage_off */
  wire _unused = &{ena, s_cs[2], s_mosi[2], sh_in[7], ui_in[7:5], pc[5:3], rx_full, 1'b0};
  /* verilator coverage_on */
`ifdef FORMAL
  // ---- watchdog properties W1-W4 (formal/wdt.sby: core and USB abstracted to free outputs, so pc and
  // wait_stall are arbitrary; host SPI commands are free too). f_any counts consecutive clocks stalled
  // on one WAIT pc with the watchdog enabled; f_lim additionally restarts when the limit changes or
  // the watchdog fires.
  reg f_init = 1'b1; always @(posedge clk) f_init <= 1'b0;
  always @(*) if (f_init) assume (!rst_n);
  reg [16:0] f_any, f_lim; reg [7:0] f_plim; reg f_pwdt;
  wire f_stall = wstall && pc == wdt_pc && wdt_lim != 0 && !soft_rst;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin f_any <= 0; f_lim <= 0; f_plim <= 0; f_pwdt <= 0; end
    else begin
      f_plim <= wdt_lim; f_pwdt <= wdt_r;
      f_any <= !f_stall ? 17'd0 : (f_any == 17'h1ffff ? f_any : f_any + 17'd1);
      f_lim <= (!f_stall || wdt_fire || wdt_lim != f_plim) ? 17'd0 : (f_lim == 17'h1ffff ? f_lim : f_lim + 17'd1);
    end
  // M1 listen-only: in MONITOR mode the chip drives no pin, whatever the core/USB/host do
  always @(*) if (mon) M1_monitor_never_drives: assert (uio_oe == 8'h00);
  always @(*) if (rst_n && !f_init) begin
    W1_no_early_fire: assert (!wdt_fire || f_any >= {1'b0, wdt_lim, 8'hff});
    W2_no_missed_fire: assert (f_lim <= {1'b0, wdt_lim, 8'hff} || wdt_lim == 0 || wdt_lim != f_plim);
    W3_disabled_never_fires: assert (wdt_lim != 0 || !wdt_fire);
    H_cnt_le_any: assert ({1'b0, wdt_cnt} <= f_any);
    H_cnt_ge_lim: assert ({1'b0, wdt_cnt} >= f_lim);
  end
  always @(posedge clk) if (rst_n && !f_init && !$past(f_init) && $past(rst_n))
    W4_sticky_only_by_fire: assert (!(wdt_r && !f_pwdt) || $past(wdt_fire));
`endif
endmodule
