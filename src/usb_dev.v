/*
 * Copyright (c) 2026 Harshitha Venkatesh
 * SPDX-License-Identifier: Apache-2.0
 *
 * Minimal USB 1.1 device: control endpoint 0 only, enough to enumerate.
 * AI-ASSISTED (LLM draft, then formally/simulation verified - see docs/AI_USB.md).
 * Supports: bus reset, SETUP/IN/OUT tokens with CRC5 + address/endpoint match, DATA0/1 with
 * CRC16, ACK/NAK/STALL, GET_DESCRIPTOR(device, configuration), SET_ADDRESS, SET_CONFIGURATION,
 * data toggle, retransmission when the host's ACK is lost. Everything else is STALLed.
 * Not supported (honest scope): other endpoints, suspend/resume, SOF timing, string descriptors.
 */
`default_nettype none

module usb_dev (
    input  wire clk, input wire rst_n,
    input  wire en,            // USB mode enable
    input  wire ls,            // 1 = low speed (1.5 Mb/s, P=32), 0 = full speed (12 Mb/s, P=4 @48 MHz)
    input  wire dp_i, input wire dm_i,   // synchronised pad inputs
    output wire dp_o, output wire dm_o, output wire d_oe,
    output wire pu_o,          // drives the external 1.5k pull-up (D+ for FS, D- for LS)
    output reg  [6:0] addr, output reg configured, output reg [7:0] last_req, output reg [7:0] pkts
);
  /* verilator coverage_off */ // P - 1 = 3 or 31: bits 1:0 constant 1 by construction
  wire [4:0] last = ls ? 5'd31 : 5'd3;
  /* verilator coverage_on */
  wire dj = ls ? (!dp_i && dm_i) : (dp_i && !dm_i);
  wire dk = ls ? (dp_i && !dm_i) : (!dp_i && dm_i);
  wire se0 = !dp_i && !dm_i;

  // ---------------- bit layer
  wire byte_v, pkt_start, pkt_end, pkt_ok, crc5_ok, crc16_ok; wire [7:0] byte_d;
  wire tx_busy; reg resp;
  // receiver held idle while we transmit and during our bus turnaround (a host never transmits then;
  // this keeps line noise during the turnaround from completing a second packet, see D7/D8)
  usb_rx rx (.clk(clk), .rst_n(rst_n), .en(en && !tx_busy && !resp), .last(last), .dj(dj), .dk(dk),
             .byte_v(byte_v), .byte_d(byte_d), .pkt_start(pkt_start), .pkt_end(pkt_end), .pkt_ok(pkt_ok),
             .crc5_ok(crc5_ok), .crc16_ok(crc16_ok));
  reg tx_start; reg [3:0] tx_pid, tx_len; reg tx_crc; wire [2:0] tx_idx; wire [7:0] tx_data;
  wire tx_oe, tx_k, tx_se0;
  usb_tx tx (.clk(clk), .rst_n(rst_n), .last(last), .start(tx_start), .pid(tx_pid), .len(tx_len),
             .crc_en(tx_crc), .idx(tx_idx), .data(tx_data), .busy(tx_busy), .oe(tx_oe), .drv_k(tx_k), .drv_se0(tx_se0));
  wire lj = !tx_k && !tx_se0, lk = tx_k && !tx_se0;
  assign dp_o = ls ? lk : lj;
  assign dm_o = ls ? lj : lk;
  assign d_oe = en && tx_oe;
  assign pu_o = en;

  // ---------------- descriptor ROM: device (0..17) + configuration+interface (18..35)
  reg [5:0] ptr; reg [4:0] rem;   // rem <= 18 (formal D3)
  wire [5:0] ra = ptr + {3'b0, tx_idx};
  reg [7:0] rom;
  always @(*) case (ra)
    6'd0: rom = 8'h12; 6'd1: rom = 8'h01; 6'd2: rom = 8'h10; 6'd3: rom = 8'h01;
    6'd7: rom = 8'h08; 6'd8: rom = 8'h09; 6'd9: rom = 8'h12; 6'd10: rom = 8'h01;  // VID 0x1209
    6'd13: rom = 8'h01; 6'd17: rom = 8'h01;                                      // bcdDevice, nConfigs
    6'd18: rom = 8'h09; 6'd19: rom = 8'h02; 6'd20: rom = 8'h12; 6'd22: rom = 8'h01; 6'd23: rom = 8'h01;
    6'd25: rom = 8'h80; 6'd26: rom = 8'h32;
    6'd27: rom = 8'h09; 6'd28: rom = 8'h04; 6'd32: rom = 8'hFF;
    // 36,37: GET_STATUS reply (0,0: bus powered, no remote wakeup); 38: GET_CONFIGURATION reply
    6'd38: rom = {7'd0, configured};
    default: rom = 8'h00;
  endcase
  assign tx_data = rom;

  // ---------------- packet capture
  reg [3:0] n;  reg [7:0] pid, b1, b2, b3, b4, b7, b8;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin n <= 0; pid <= 0; b1 <= 0; b2 <= 0; b3 <= 0; b4 <= 0; b7 <= 0; b8 <= 0; end
    else if (pkt_start) n <= 0;
    else if (byte_v) begin
      if (n != 4'd15) n <= n + 4'd1;
      case (n) 4'd0: pid <= byte_d; 4'd1: b1 <= byte_d; 4'd2: b2 <= byte_d; 4'd3: b3 <= byte_d;
               4'd4: b4 <= byte_d; 4'd7: b7 <= byte_d; 4'd8: b8 <= byte_d; default: ; endcase
    end
  wire pid_ok = pid[3:0] == ~pid[7:4] && n != 0;     // review R1: a SYNC+EOP with no PID must not reuse the old PID
  wire tok_match = n == 4'd3 && crc5_ok && b1[6:0] == addr && {b2[2:0], b1[7]} == 4'd0;
  wire is_data = pid[3:0] == 4'h3 || pid[3:0] == 4'hB;

  // ---------------- control endpoint
  localparam M_IDLE = 2'd0, M_IN = 2'd1, M_STAT_IN = 2'd2, M_STALL = 2'd3;
  localparam T_NONE = 2'd0, T_SETUP = 2'd1, T_OUT = 2'd2;
  reg [1:0] mode; reg [1:0] tok; reg tog; reg await_ack; reg [3:0] sent; reg [6:0] new_addr; reg set_addr;
  reg [3:0] rpid, rlen; reg rcrc; reg [6:0] ta; reg [7:0] se0c;
  // bytes the host may get: min(wLength, size of the reply)
  /* verilator coverage_off */ // bits 2,3 of size are 0 in every reply size (2, 1, 18)
  reg [4:0] size;
  /* verilator coverage_on */
  wire [4:0] want = (b8 != 0 || b7 > {3'b0, size}) ? size : b7[4:0];
  always @(*) case (b2) 8'h00: size = 5'd2; 8'h08: size = 5'd1; default: size = 5'd18; endcase
  wire [3:0] chunk = (rem > 5'd8) ? 4'd8 : rem[3:0];

  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      addr <= 0; configured <= 0; last_req <= 0; pkts <= 0; mode <= M_IDLE; tok <= T_NONE; tog <= 0;
      await_ack <= 0; sent <= 0; new_addr <= 0; set_addr <= 0; ptr <= 0; rem <= 0;
      resp <= 0; rpid <= 0; rlen <= 0; rcrc <= 0; ta <= 0; se0c <= 0;
      tx_start <= 0; tx_pid <= 0; tx_len <= 0; tx_crc <= 0;
    end else begin
      tx_start <= 0;
      // bus reset: SE0 for > 255 clocks (5.3 us @48 MHz) while not transmitting
      se0c <= (en && se0 && !tx_busy) ? (se0c == 8'hff ? se0c : se0c + 8'd1) : 8'd0;
      if (!en || se0c == 8'hff) begin
        addr <= 0; configured <= 0; mode <= M_IDLE; tok <= T_NONE; await_ack <= 0; set_addr <= 0; resp <= 0;
      end else begin
        // response after a ~3-bit-time bus turnaround, counted from the last SE0 clock (USB 2.0
        // 7.1.18.1: >= 2 bit times after the host's SE0-to-J; formal D14). Review R7 (2026-10-31,
        // iteration 4): the count used to start at the first SE0 sample, so an LS reply began 1.6 bit
        // times after the host's SE0-to-J; found by the inter-packet-delay check added for mutant A431.
        if (resp) begin
          if (se0) ta <= 0;
          else if (ta == {last, 1'b0} + {2'b0, last}) begin
            resp <= 0; tx_start <= 1; tx_pid <= rpid; tx_len <= rlen; tx_crc <= rcrc;
          end else ta <= ta + 7'd1;
        end
        if (pkt_end && pkt_ok && pid_ok) begin
          pkts <= pkts + 8'd1;
          if (pid[3:0] == 4'hD || pid[3:0] == 4'h9 || pid[3:0] == 4'h1) begin      // SETUP / IN / OUT
            tok <= T_NONE;
            if (tok_match) begin
              await_ack <= 0;
              if (pid[3:0] == 4'hD) tok <= T_SETUP;
              else if (pid[3:0] == 4'h1) tok <= T_OUT;
              else begin                                              // IN
                resp <= 1; ta <= 0; rcrc <= 0; rlen <= 0;
                case (mode)
                  M_IN:      begin rpid <= tog ? 4'hB : 4'h3; rlen <= chunk; rcrc <= 1; sent <= chunk; await_ack <= 1; end
                  M_STAT_IN: begin rpid <= 4'hB; rcrc <= 1; sent <= 0; await_ack <= 1; end
                  M_STALL:   rpid <= 4'hE;
                  default:   rpid <= 4'hA;                            // NAK
                endcase
              end
            end
          end else if (is_data && crc16_ok && tok != T_NONE) begin
            tok <= T_NONE; resp <= 1; ta <= 0; rlen <= 0; rcrc <= 0; rpid <= 4'h2;      // ACK
            if (tok == T_SETUP && n == 4'd11 && pid[3:0] == 4'h3) begin
              last_req <= b2; tog <= 1; ptr <= 0; set_addr <= 0;
              // review R2: the request type (b1) is checked; review R3: GET_STATUS / GET_CONFIGURATION
              // (USB 2.0 ch. 9, used by compliance tools); review R5: SET_CONFIGURATION > 1 and
              // SET_ADDRESS > 127 are request errors (STALL)
              if (b1 == 8'h80 && b2 == 8'h06 && (b4 == 8'h01 || b4 == 8'h02)) begin
                mode <= M_IN; ptr <= (b4 == 8'h02) ? 6'd18 : 6'd0; rem <= want;
              end else if (b1 == 8'h80 && b2 == 8'h00) begin mode <= M_IN; ptr <= 6'd36; rem <= want; end
              else if (b1 == 8'h80 && b2 == 8'h08) begin mode <= M_IN; ptr <= 6'd38; rem <= want; end
              else if (b1 == 8'h00 && b2 == 8'h05 && !b3[7] && b4 == 0) begin
                mode <= M_STAT_IN; new_addr <= b3[6:0]; set_addr <= 1; end
              else if (b1 == 8'h00 && b2 == 8'h09 && b3[7:1] == 0 && b4 == 0) begin
                mode <= M_STAT_IN; configured <= b3[0]; end
              else mode <= M_STALL;
            end else if (tok == T_OUT) begin
              if (mode == M_IN) mode <= M_IDLE;                       // status stage of a read
              else if (mode == M_STALL) rpid <= 4'hE;
            end else rpid <= 4'hE;                                     // malformed SETUP (tok is T_SETUP here: D11)
          end else if (pid[3:0] == 4'h2 && n == 4'd1 && await_ack) begin      // host ACK
            await_ack <= 0;
            if (mode == M_IN) begin ptr <= ptr + {2'b0, sent}; rem <= rem - {1'b0, sent}; tog <= !tog; end
            else begin mode <= M_IDLE;   // M_STAT_IN (await_ack implies M_IN or M_STAT_IN: proven, formal/usb_dev.sv D4)
              if (set_addr) addr <= new_addr; set_addr <= 0; end
          end
        end
      end
    end

`ifdef FORMAL
  // ---- device-level safety properties, unbounded (formal/usb_dev.sby, abc pdr; free D+/D-, en, ls)
  reg f_past = 1'b0;
  always @(posedge clk) f_past <= 1'b1;
  initial assume (!rst_n);
  always @(*) if (!f_past) assume (!rst_n); else assume (rst_n);
  (* anyconst *) reg f_ls;
  always @(*) assume (ls == f_ls);                               // speed strap is static
  wire f_ack_stat = pkt_end && pkt_ok && pid_ok && pid[3:0] == 4'h2 && n == 4'd1 && await_ack && mode == M_STAT_IN;
  always @(*) if (f_past) begin
    assert (mode <= M_STALL);                                    // D1 control FSM in a legal state
    assert (!await_ack || mode == M_IN || mode == M_STAT_IN);    // D2 (makes the line-135 else unreachable)
    assert (rem <= 5'd18 && {1'b0, ptr} + {2'b0, rem} <= 7'd39); // D3 descriptor reads stay inside the ROM
    assert (!(await_ack && mode == M_IN) || {1'd0, sent} <= rem); // D3b chunk never past remaining
    assert (sent <= 4'd8 && rlen <= 4'd8 && tx_len <= 4'd8);     // D4 packet length <= wMaxPacketSize
    assert (!resp || rpid == 4'h2 || rpid == 4'h3 || rpid == 4'hA || rpid == 4'hB || rpid == 4'hE); // D5
    assert (!d_oe || tx_busy);                                   // D6 never drive the bus when not sending
    assert (!(tx_start && tx_busy));                             // D7 no start while transmitting
    assert (!(resp && tx_busy));                                 // D8 one reply at a time
    assert (tok != 2'd3);                                        // D11 token state legal
    // D12/D13 justify the Verilator coverage exclusions (VERIFICATION §3): these bits never toggle
    assert (last[1:0] == 2'b11);                                 // D12 bit time is 4 or 32 clocks
    assert (size[3:2] == 2'b00);                                 // D13 reply sizes 2, 1, 18 only
    // D14 bus turnaround (USB 2.0 7.1.18.1, review R7): a reply starts only after >= 3*(P-1) clocks
    // with no SE0 on the line, i.e. >= 2 bit times after the host's SE0-to-J at either speed
    assert (!tx_start || f_quiet >= {1'b0, last, 1'b0} + {3'b0, last});
    // D15 every data packet the device sends carries a CRC16 (a non-empty payload is never sent with
    // crc_en = 0); makes the usb_tx "data, no CRC" branch unreachable (mutants A161/A162, 2026-11-01)
    assert (!resp || rlen == 4'd0 || rcrc);
    assert (!tx_start || tx_len == 4'd0 || tx_crc);
  end
  reg [7:0] f_quiet = 8'd0;                                      // clocks since the last SE0 (saturating)
  always @(posedge clk) f_quiet <= se0 ? 8'd0 : (f_quiet == 8'hff ? f_quiet : f_quiet + 8'd1);
  always @(posedge clk) if (f_past && $past(f_past) && $past(rst_n)) begin
    // D9 the address only changes by bus reset/disable (to 0) or in the status stage of SET_ADDRESS
    if (addr != $past(addr)) assert (addr == 0 || ($past(f_ack_stat) && $past(set_addr) && addr == $past(new_addr)));
    // D10 configured only rises through SET_CONFIGURATION(1)
    if (configured && !$past(configured)) assert ($past(pkt_end) && $past(last_req) != 8'h09 || last_req == 8'h09);
  end
  always @(posedge clk) begin
    cover (configured && addr == 7'h2A);
    cover (mode == M_IN && await_ack);
  end
`endif
endmodule
