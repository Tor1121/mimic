`default_nettype none
// Cut at the first synchronised SE0 sample of a correctly received packet.
// Time t is relative to the first raw SE0 sample. Pin 0 is D+ at low
// speed and D- at full speed. J=10, K=01, SE0=00 at both speeds.
module reply(input wire clk, input wire [1:0] host);
    `include "usb_image.vh"
    (* anyconst *) reg [5:0] se0;
    (* anyconst *) reg ready, stalled;
    reg [7:0] t = 2;
    reg seen = 0, chose_ack = 0;
    reg [1:0] sync0 = 0, sync1 = 0;
    reg [1:0] oe = 0, pad = 2;
    reg match_q;
    reg [1:0] flags = 0;
    wire [7:0] irq = {1'b0, stalled, 4'd0, flags};
    wire [31:0] pins = {4'd0, |sync1, match_q, 1'b0, ACK, irq, 14'd0, sync1};
    wire [31:0] pv[0:2], pm[0:2], dv[0:2], dm[0:2];
    wire [7:0] set_irq[0:2], clr_irq[0:2];
    wire [4:0] pc[0:2];

    genvar i;
    for (i=0; i<2+(FS && ACK); i=i+1) begin : sm
        localparam [511:0] ROM = i == 2 ? TOKEN_ROM : i ? HS_ROM : RX_ROM;
        localparam [31:0] DIV = i == 2 ? TOKEN_CLKDIV : i ? HS_CLKDIV : RX_CLKDIV;
        wire [15:0] div_cnt;
        wire [23:0] wdt_cnt;
        wire [31:0] state, x, y, isr, osr;
        wire [4:0] delay = state[20:16];
        wire flip;
        // All IRQ instructions in these images use absolute flag numbers.
        mimic_sm dut (
            .clk(clk), .rst_n(1'b1), .en(1'b1), .restart(1'b0), .clkdiv_restart(1'b0),
            .pad_oe({6'b0,oe}), .cod_nrzi(1'b1), .cod_stuff(3'd6), .cod_idle(1'b0),
            .cod_manch(1'b0), .cod_lvl(1'b0), .mrx_valid(1'b0), .mrx_bit(1'b0),
            .force_valid(1'b0), .force_instr(16'd0),
            .cfg_clkdiv(DIV), .cfg_execctrl(i == 2 ? TOKEN_EXECCTRL : i ? HS_EXECCTRL : RX_EXECCTRL),
            .cfg_shiftctrl(i == 2 ? TOKEN_SHIFTCTRL : i ? HS_SHIFTCTRL : RX_SHIFTCTRL),
            .cfg_pinctrl(i == 2 ? TOKEN_PINCTRL : i ? HS_PINCTRL : RX_PINCTRL),
            .cfg_extctrl(i == 2 ? TOKEN_EXTCTRL : i ? HS_EXTCTRL : RX_EXTCTRL),
            .cfg_wdt_limit(i == 2 ? TOKEN_WDT_LIMIT : i ? HS_WDT_LIMIT : RX_WDT_LIMIT),
            .pc_o(pc[i]), .mem_instr(ROM[16*pc[i] +: 16]),
            .pins(pins), .irq(irq), .irq_set(set_irq[i]), .irq_clr(clr_irq[i]),
            .tx_empty(i || ACK || !ready), .tx_level(i || ACK || !ready ? 4'd0 : 4'd2),
            .tx_data(32'd0), .rx_full(1'b0), .rx_level(4'd0),
            .crc_send(1'b0), .crc_send_bit(1'b0), .pages_en(1'b0),
            .pins_val(pv[i]), .pins_mask(pm[i]), .dirs_val(dv[i]), .dirs_mask(dm[i]),
            .div_cnt(div_cnt), .wdt_cnt(wdt_cnt), .cod_tx_flip(flip),
            .dbg_state(state), .dbg_isr(isr), .dbg_osr(osr), .dbg_x(x), .dbg_y(y)
        );

        initial begin
            assume(div_cnt < DIV[31:16] && state[27:25] == 0 && !flip);
            if (i == 2) begin
                // SM0 handed over the token and is watching for DATA SE0.
                assume(pc[i] == 19 && delay == 0);
            end else if (i) begin
                assume(pc[i] == 0 && delay == 0);
                assume(y == HS_Y && isr == HS_ISR);
            end else if (ACK) begin
                assume(delay == 0 && wdt_cnt == 0);
                if (FS) begin
                    assume(pc[i] >= 19 && pc[i] <= 23);
                    assume(x != 0 && y != 0);
                end else assume(pc[i] == 19 || pc[i] == 20);
            end else begin
                assume(pc[i] >= (FS ? 23 : 25) && pc[i] <= 26);
                assume(delay <= FS && isr == y);
                // Only the count and the first bit of SYNC are consumed.
                if (ready) assume(state[13:8] == 0 && !osr[17]);
            end
        end
    end

    // mimic_core, including registered IRQ handoff and pad priority.
    wire [1:0] first_pad = (pad & ~pm[0][1:0]) | (pv[0][1:0] & pm[0][1:0]);
    wire [1:0] first_oe = (oe & ~dm[0][1:0]) | (dv[0][1:0] & dm[0][1:0]);
    wire [1:0] token_set = FS && ACK ? set_irq[2][1:0] : 0;
    wire [1:0] token_clr = FS && ACK ? clr_irq[2][1:0] : 0;
    always @(posedge clk) begin
        if (FS && ACK && !seen) begin
            assert(pm[2][1:0] == 0 && dm[2][1:0] == 0);
            assert(!token_set[0]);
        end
        t <= t + 1;
        sync0 <= (host & ~oe) | (pad & oe);
        sync1 <= sync0;
        match_q <= sync1[0];
        flags <= (flags & ~(token_clr | clr_irq[0][1:0] | clr_irq[1][1:0])) |
                 token_set | set_irq[0][1:0] | set_irq[1][1:0];
        pad <= (first_pad & ~pm[1][1:0]) | (pv[1][1:0] & pm[1][1:0]);
        oe <= (first_oe & ~dm[1][1:0]) | (dv[1][1:0] & dm[1][1:0]);
    end

    initial assume(se0 >= SHORTEST && se0 <= LONGEST);
    // Only the negative controls and the two replay witnesses pick a
    // particular arrival. Keep the deadline independent of the image.
`ifdef SHORT
    initial assume(se0 == 3 && pc[0] == 19 && match_q);
`elsif SEVEN
    initial assume(se0 == 7 && pc[0] == 21 && match_q);
`elsif LATE
    initial assume(se0 == (FS ? 8 : 32) && pc[0] == 19 && match_q);
`endif
    wire [7:0] age = t - se0;
    wire first_k = oe == 3 && pad == 1;
    always @(posedge clk) begin
        assume(host == (t < se0 ? 0 : 2));
        if (!seen) begin
            assert(oe == 0 || (oe == 3 && (pad == 2 || pad == 1)));
            // SM3 samples the reply selector at JMP PIN, after WAIT IRQ0.
            if (pc[1] == 2) begin
                assert(flags[1] == ACK);
                chose_ack <= flags[1];
            end
            if (first_k) begin
                assert(t >= se0 && age >= MINIMUM);
`ifndef SPEC_ONLY
                // Check the independent model envelopes as well.
                if (ACK) assert(age >= (FS ? 16 : 36) && age <= (FS ? 25 : 78));
                else if (ready) assert(age >= (FS ? 11 : 35) && age <= (FS ? 20 : 74));
                else if (stalled) assert(age >= (FS ? 17 : 56) && age <= (FS ? 26 : 98));
                else assert(age >= (FS ? 16 : 52) && age <= (FS ? 25 : 94));
`endif
                seen <= 1;
                if (ACK) begin
                    // SM3 must actually have selected its ACK path.
                    assert(chose_ack);
                    cover(1);
                end
                else begin
                    cover(ready);
                    cover(!ready && !stalled);
                    cover(!ready && stalled);
                end
            end
            if (t == se0 + LIMIT) assert(first_k);
        end
    end
endmodule
