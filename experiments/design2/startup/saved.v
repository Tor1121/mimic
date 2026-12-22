`default_nettype none

// Run the two actual images from reset. Both machines see the same free
// inputs each cycle, including arbitrary FIFO backpressure and CRC_OK.
module saved(input clk, valid, rx, full, input [3:0] level,
             input [31:0] pins, input [7:0] flags);
    `include "images.vh"
    reg live = 0, held = 0, good, blocked = 0;
    wire [4:0] pc [0:1];
    wire [31:0] x [0:1], y [0:1], isr [0:1], osr [0:1], state [0:1];
    wire [15:0] div [0:1];
    wire [23:0] count [0:1];
    wire [31:0] data [0:1];
    wire push [0:1];
    wire [95:0] effects [0:1];

    genvar i;
    generate for (i=0; i<2; i=i+1) begin: compare
        wire [511:0] image = i == 0 ? ORIGINAL : TRIAL;
        wire [15:0] instruction = image[16 * pc[i] +: 16];
`ifdef ZERO
        wire [15:0] word = i == 1 && pc[i] == 18 ? 16'ha0e3 : instruction;
`else
        wire [15:0] word = instruction;
`endif
        wire [31:0] pout, pmask, dmask;
        wire [2:0] control, change;
        wire [7:0] set, clear;
        wire take, step, bit_out, sent, pop, timeout, wait_tx, wait_rx;
        mimic_sm machine(
            .clk(clk), .rst_n(live), .en(1'b1), .restart(1'b0), .clkdiv_restart(1'b0),
            .pad_oe(8'd0), .cod_nrzi(1'b0), .cod_stuff(3'd0), .cod_idle(1'b0),
            .cod_manch(1'b1), .cod_lvl(1'b0), .mrx_valid(valid), .mrx_bit(rx),
            .force_valid(1'b0), .force_instr(16'd0), .pc_o(pc[i]),
            .cfg_clkdiv(CLKDIV), .cfg_execctrl(EXECCTRL), .cfg_shiftctrl(SHIFTCTRL),
            .cfg_pinctrl(PINCTRL), .cfg_extctrl(EXTCTRL), .cfg_wdt_limit(WDT_LIMIT),
            .mem_instr(word), .pins(pins), .irq(flags),
            .tx_empty(1'b1), .tx_data(32'd0), .tx_level(4'd0), .tx_pop(pop),
            .rx_full(full), .rx_level(level), .rx_push(push[i]), .rx_data(data[i]),
            .pins_mask(pmask), .pins_val(pout), .dirs_mask(dmask),
            .crc_send(1'b0), .crc_send_bit(1'b0), .pages_en(1'b0),
            .mrx_take(take), .crc_step(step), .crc_step_bit(bit_out), .crc_sent(sent),
            .crc_pins_val(control), .crc_pins_mask(change), .irq_set(set), .irq_clr(clear),
            .txstall(wait_tx), .rxstall(wait_rx), .wdt_fire(timeout),
            .dbg_state(state[i]), .dbg_x(x[i]), .dbg_y(y[i]), .dbg_isr(isr[i]),
            .dbg_osr(osr[i]), .div_cnt(div[i]), .wdt_cnt(count[i]));
        assign effects[i] = {2'b0, pmask, pmask & pout, change, control & change, set, clear,
                             take, step, step & bit_out, sent, pop, timeout, wait_tx, wait_rx};
        always @(posedge clk) if (live) begin
            assert(!dmask);
            assert(!div[i] && !state[i][27:16]);
        end
    end endgenerate

    wire [4:0] at = pc[0];
    always @(posedge clk) begin
        live <= 1;
        if (live) begin
            assert(at <= 20 && at == pc[1]);
            assert(x[0] == x[1] && y[0] == y[1] && count[0] == count[1]);
            assert(effects[0] == effects[1] && push[0] == push[1]);
            if (at == 7)
                assert(osr[0] == osr[1] && state[0][13:8] == state[1][13:8]);
            if (at == 18) begin
                assert(!isr[0] && !state[0][5:0]);
                held <= 1;
                good <= pins[24];
            end
            if (at == 19) begin
                assert(held && !isr[1] && !state[1][5:0]);
                assert(isr[0][30] == good && state[0][5:0] == 2);
                if (push[0]) assert(data[0][30] == good && data[1] == 0);
            end else begin
                assert(isr[0] == isr[1] && state[0][5:0] == state[1][5:0]);
                if (push[0]) assert(data[0] == data[1]);
            end

            // Until the next arm the host can read this sample even if
            // the shared CRC has changed and the queue was full.
            if (at == 2) held <= 0;
            if (held) begin
                assert(at == 19 || at == 20 || at <= 2);
                assert(osr[1][0] == good);
            end
            if (at == 19 && full) blocked <= 1;
            if (at == 2) blocked <= 0;
            cover(blocked && at == 0 && held && good && !pins[24]);
        end
    end
endmodule
