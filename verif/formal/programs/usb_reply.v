`default_nettype none
module usb_reply(input wire clk);
    `include "image.vh"
    (* anyconst *) reg stalled;
`ifdef EXAMPLE
    // A plain token and one containing a stuff bit.
    wire [6:0] address = stalled ? 127 : 0;
    wire [64:0] packet = stalled ? request(127) : request(0);
`else
    (* anyconst *) reg [6:0] address;
    wire [64:0] packet = request(address);
`endif

    // One reset edge, then execute the driver's preloads while disabled.
    reg [2:0] boot = 0;
    wire run = boot == 6;
    reg [7:0] t = 0;
    always @(posedge clk)
        if (!run) boot <= boot + 1;
        else if (t < 240) t <= t + 1;

    // Align stuffed and ordinary requests at SE0. The 32-bit requests
    // have one extra J before sync. Only the two nominal covers and
    // the delayed program copies use a fixed eight-clock SE0.
`ifdef EXAMPLE
    wire [3:0] width = 8;
`else
    (* anyconst *) reg [3:0] width;
    initial assume(width >= 3 && width <= 9);
`endif
    wire [7:0] idle_at = 132 + width;
    wire dm = packet[t[7:2]];
    wire [1:0] host = t < 132 ? {~dm,dm} : t < idle_at ? 2'b00 : 2'b10;
    reg [1:0] sync0 = 2, sync1 = 2, oe = 0, level = 2;
    reg [7:0] irq = 0;
    wire [31:0] pins = {4'b0, |sync1, 3'b0, irq, 14'd0, sync1};
    wire [31:0] pm [2:3], pv [2:3], wm [2:3], wv [2:3];
    wire [7:0] raise [2:3], clear [2:3];
    wire [4:0] pc [2:3];
    wire [31:0] state [2:3];
    for (genvar i=2; i<=3; i=i+1) begin: machines
        localparam IN = i == 2;
        localparam [511:0] ROM = IN ? IN_ROM : HS_ROM;
        // IN loads Y then empties OSR. HS loads ISR, then Y.
        wire [15:0] forced = boot == 1 ? 16'h80a0 :
            boot == 2 ? (IN ? 16'ha047 : 16'ha0c7) :
            boot == 3 ? (IN ? 16'h6060 : 16'h80a0) :
            IN ? {11'd0,IN_ENTRY} : 16'ha047;
        mimic_sm #(.SM_ID(i)) dut (
            .clk(clk), .rst_n(boot != 0), .en(run), .restart(1'b0), .clkdiv_restart(1'b0),
            .pad_oe({6'b0,oe}), .cod_nrzi(1'b1), .cod_stuff(3'd6), .cod_idle(1'b0),
            .cod_manch(1'b0), .cod_lvl(1'b0), .mrx_valid(1'b0), .mrx_bit(1'b0),
            .force_valid(boot >= 1 && boot <= 4), .force_instr(forced),
            .cfg_clkdiv(IN ? IN_CLKDIV : HS_CLKDIV), .cfg_execctrl(IN ? IN_EXECCTRL : HS_EXECCTRL),
            .cfg_shiftctrl(IN ? IN_SHIFTCTRL : HS_SHIFTCTRL), .cfg_pinctrl(IN ? IN_PINCTRL : HS_PINCTRL),
            .cfg_extctrl(IN ? IN_EXTCTRL : HS_EXTCTRL), .cfg_wdt_limit(24'd0),
            .pc_o(pc[i]), .dbg_state(state[i]), .mem_instr(ROM[16*pc[i] +: 16]), .pins(pins), .irq(irq),
            .irq_set(raise[i]), .irq_clr(clear[i]),
            .tx_empty(boot != 2 && (IN || boot != 4)),
            .tx_data(IN ? packet[64:33] : boot == 2 ? ACK : REPLIES),
            .tx_level(4'd0), .rx_full(1'b0), .rx_level(4'd0),
            .crc_send(1'b0), .crc_send_bit(1'b0), .pages_en(1'b0),
            .pins_val(pv[i]), .pins_mask(pm[i]), .dirs_val(wv[i]), .dirs_mask(wm[i])
        );
    end
    // Specialise mimic_core's registered IRQ and masked writes, SM3 last.
    always @(posedge clk) begin
        sync0 <= run ? (oe & level) | (~oe & host) : 2'b10;
        sync1 <= sync0;
        irq <= run ? (irq & ~(clear[2] | clear[3])) | raise[2] | raise[3]
                   : {1'b0,stalled,6'b0};
        if (run) begin
            level <= (((level & ~pm[2]) | (pv[2] & pm[2])) & ~pm[3]) | (pv[3] & pm[3]);
            oe <= (((oe & ~wm[2]) | (wv[2] & wm[2])) & ~wm[3]) | (wv[3] & wm[3]);
        end
    end

    wire [7:0] first = stalled ? 159 : 158;
    wire [7:0] elapsed = t - first;
    wire [15:0] reply = stalled ? STALL : NAK;
    wire bit_dm = reply[elapsed[5:2]];
    wire k = oe == 3 && level == 1;
    reg seen = 0;
    always @(posedge clk) if (run && t < 240) begin
        if (k) seen <= 1;
        if (t < idle_at + 8) assert(!k);
`ifdef LIMIT_ONLY
        if (t == idle_at + 30) assert(seen || k);
`else
        if (t == idle_at + 26) assert(seen || k);
`endif
`ifndef LIMIT_ONLY
        if (t < first-6 || t >= first+76) assert(oe == 0);
        else if (t < first) assert(oe == 3 && level == 2);
        else if (elapsed < 64) assert(oe == 3 && level == {~bit_dm,bit_dm});
        else if (elapsed < 72) assert(oe == 3 && level == 0);
        else assert(oe == 3 && level == 2);
`endif
        cover(t == first && k && !seen && !stalled && address == 0);
        cover(t == first && k && !seen && stalled && address == 127);
    end

    // A second, independent count bounds the transaction prefix. Once
    // 246 clocks have elapsed, both machines must stay in their idle
    // waits indefinitely. Prove this state rather than assuming it.
    reg [245:0] prefix = {246{1'b1}};
    always @(posedge clk) begin
        prefix <= prefix >> 1;
        if (!prefix[0]) begin
            assert(run && t == 240);
            assert(oe == 0 && level == 2 && sync0 == 2 && sync1 == 2);
            assert(!irq[0] && pc[2] == IN_ENTRY && pc[3] == HS_ENTRY);
            assert(state[2][27:25] == 0 && state[3][27:25] == 0);
        end
    end
endmodule
