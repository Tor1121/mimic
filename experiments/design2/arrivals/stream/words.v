`default_nettype none
// One arm of the shipped receive program. The line state, bit values
// and time of each new bit are unconstrained.
module words(input clk, input arm, input [31:0] pins, input valid, input bit_value, input block_write);
    `include "image.vh"
    reg run = 0, issued = 0;
    reg [7:0] irq = 0;
    wire [4:0] pc;
    wire [7:0] set_flags, clear_flags;
    wire take, push;
    wire [31:0] x, y, state, isr, osr;
    reg [13:0] used = 0;
    reg done = 0;
    wire [5:0] partial = state[5:0];
`ifdef SHORT
    wire [31:0] config_shift = (RX_SHIFTCTRL & ~32'h01f00000) | 32'h00800000;
`else
    wire [31:0] config_shift = RX_SHIFTCTRL;
`endif
`ifdef PROVE
    wire full = block_write;
`else
    wire full = 0;
`endif
    mimic_sm #(.SM_ID(0), .MRX(1)) machine (
        .clk(clk), .rst_n(run), .en(run), .restart(1'b0), .clkdiv_restart(1'b0),
        .pad_oe(8'd0), .cod_nrzi(1'b0), .cod_stuff(3'd0), .cod_idle(1'b0),
        .cod_manch(1'b1), .cod_lvl(1'b0), .mrx_valid(valid), .mrx_bit(bit_value),
        .mrx_take(take), .force_valid(1'b0), .force_instr(16'd0), .pc_o(pc),
        .cfg_clkdiv(RX_CLKDIV), .cfg_execctrl(RX_EXECCTRL),
        .cfg_shiftctrl(config_shift), .cfg_pinctrl(RX_PINCTRL),
        .cfg_extctrl(RX_EXTCTRL), .cfg_wdt_limit(RX_WDT_LIMIT),
        .mem_instr(RX_ROM[16*pc +: 16]), .pins(pins), .irq(irq),
        .tx_empty(1'b1), .tx_data(32'd0), .tx_level(4'd0), .rx_full(full),
        .dbg_x(x), .dbg_y(y), .dbg_state(state),
        .dbg_isr(isr), .dbg_osr(osr),
        .rx_level(4'd0), .rx_push(push), .irq_set(set_flags), .irq_clr(clear_flags),
        .crc_send(1'b0), .crc_send_bit(1'b0), .pages_en(1'b0)
    );

    // Allow the partial word and CRC result from the beginning.
    // Every other push needs sixteen bits from the line.
    reg [5:0] allowance = 32;
    wire [6:0] available = {1'b0, allowance} + take;
    reg [14:0] recent = 0;
    reg [4:0] count;
    integer i;
    always @* begin
        count = push;
        for (i = 0; i < 15; i = i + 1) count = count + recent[i];
    end
    always @(posedge clk) begin
        run <= 1;
        if (run) begin
            if (arm && !issued) issued <= 1;
            irq <= ((irq | set_flags) & ~clear_flags) | ((arm && !issued) ? 8'h20 : 8'd0);
            if (take) used <= used + 1;
            if (pc == 20) done <= 1;
            assert(!take || valid);
            assert(!push || !full);
            assert(!push || available >= 16);
            assert(available <= 48);
            allowance <= available - (push ? 16 : 0);
            recent <= {recent[13:0], push};
            assert(count <= 3);
`ifdef PROVE
            // These are assertions too. They tie the induction step
            // to the receive loop and its partial word.
            assert(pc <= 20 && state[27:25] == 0 && state[20:16] == 0);
            assert(irq == 0 || irq == 8'h20);
            if (!issued) assert(!irq[5] && !done && pc < 2);
            if (pc == 1 && !irq[5]) assert(y == 0);
            if (pc >= 2 && pc <= 9) assert(irq[5]);
            if (pc >= 10 || done) assert(issued && !irq[5]);
            assert(!take || pc == 14);
            assert(!push || pc == 14 || pc == 17 || pc == 19);
            assert(used <= 12145);
            if (pc <= 3 || pc == 18 || pc == 20) assert(partial == 0);
            if (pc == 4) assert(partial == 4);
            if (pc == 5) assert(partial == 9);
            if (pc >= 6 && pc <= 8) assert(partial == 14);
            if (pc == 19) assert(partial == 2);
            if (pc >= 3 && pc <= 7) assert(x == 23);
            if (pc == 4) assert(isr[31:28] == 0);
            if (pc == 5) assert(isr[31:23] == {5'd23, 4'd0});
            if (pc == 6) assert(isr[31:18] == 12144);
            if (pc == 7) assert(osr[31:18] == 12144);
            if (done) assert(pc < 2 && allowance <= 15);
            else if (pc <= 13) begin
                assert(used == 0 && allowance == 32);
                if (pc >= 8) assert(x == 12144);
                if (pc >= 9) assert(partial == 0);
            end else if (pc <= 17) begin
                assert(allowance == 32 + partial);
                assert(partial == {2'd0, used[3:0]});
                if (pc == 14) assert(x + used == 12144 && used <= 12144);
                if (pc == 15) assert(x + used == 12145 && used != 0);
                if (pc == 16) assert(used == 12145);
            end else if (pc <= 19)
                assert(allowance == 16 + used[3:0]);
            else assert(allowance == used[3:0]);
`endif
            cover(count == 3 && available == 16);
        end
    end
endmodule
