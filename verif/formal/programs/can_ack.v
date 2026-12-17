`default_nettype none
// Age zero is the raw recessive RXD sample used by the delimiter IN.
// Start at its arrival through mimic_core's two synchronizer registers.
module can_ack(input wire clk, input wire rxd);
    `include "image.vh"
    (* anyconst *) reg [24:0] period;   // unsigned 16.8 plus the 65536 endpoint
    (* anyconst *) reg [7:0] fraction;
    (* anyconst *) reg [19:0] slot;     // sender's slot start, in raw sample clocks
    wire [31:0] d = period;
    wire [31:0] half_tick = ((d >> 8) + 1) >> 1;
    wire [31:0] bit_lo = (8*d) >> 8;
    wire [31:0] bit_hi = (8*d + 255) >> 8;

    reg sync0, sync1 = 1;
    reg oe = 0, txd = 0;
    wire [31:0] pm, pv, dm, dv, state;
    wire [4:0] pc;
    wire [15:0] div_cnt;
    wire [7:0] div_frac;
    wire sync_prev, flip;
    wire [2:0] cod_rx_run, cv, cm;
    wire [31:0] value, control, poly, residue;
    wire [1:0] owner;
    wire was_en, step, data_bit, ok;

    mimic_sm rx (
        .clk(clk), .rst_n(1'b1), .en(1'b1), .restart(1'b0), .clkdiv_restart(1'b0),
        .pad_oe({7'd0,oe}), .cod_nrzi(1'b0), .cod_stuff(3'd4), .cod_idle(1'b0),
        .cod_manch(1'b0), .cod_lvl(1'b1), .mrx_valid(1'b0), .mrx_bit(1'b0),
        .force_valid(1'b0), .force_instr(16'd0), .cfg_clkdiv({period[23:0],8'd0}),
        .cfg_execctrl(EXECCTRL), .cfg_shiftctrl(SHIFTCTRL),
        .cfg_pinctrl(PINCTRL), .cfg_extctrl(EXTCTRL), .cfg_wdt_limit(24'd0),
        .pc_o(pc), .mem_instr(ROM[16*pc +: 16]), .pins({7'd0,ok,22'd0,sync1,1'b0}),
        .irq(8'd0), .tx_empty(1'b1), .tx_data(32'd0), .tx_level(4'd0),
        .rx_full(1'b0), .rx_level(4'd0), .crc_send(1'b0), .crc_send_bit(1'b0),
        .crc_step(step), .crc_step_bit(data_bit), .crc_pins_val(cv), .crc_pins_mask(cm),
        .pages_en(1'b0), .pins_val(pv), .pins_mask(pm), .dirs_val(dv), .dirs_mask(dm),
        .dbg_state(state), .div_cnt(div_cnt), .div_frac(div_frac),
        .sync_prev(sync_prev), .cod_tx_flip(flip), .cod_rx_run(cod_rx_run)
    );
    mimic_crc crc (
        .clk(clk), .rst_n(1'b1), .sw_setup(1'b0), .sw_go(1'b0),
        .sw_addr(7'd0), .sw_data(32'd0), .vpin_val({6'd0,cv,3'd0}),
        .vpin_mask({6'd0,cm,3'd0}), .step({2'd0,step,1'b0}),
        .step_bit({2'd0,data_bit,1'b0}), .sent(4'd0), .ok(ok),
        .value(value), .ctrl_rd(control), .owner(owner), .was_en(was_en),
        .poly_a(poly), .res_a(residue)
    );

    wire tick = div_cnt == 0;
    wire dominant = oe && !txd;
    reg [20:0] age = 2;
    reg [3:0] ticks = 0;
    reg done = 0;
    reg active = 1;
    always @* begin
        assume(d >= 256 && d <= 65536*256);
        assume(slot >= 1 && slot <= bit_hi);
    end
    initial begin
        assume(!flip);
        assume(pc == 19 && state[20:16] == 0 && state[27:25] == 0);
        assume(tick && div_frac == fraction && sync_prev && cod_rx_run < 4);
        assume(owner == 1 && control[18:16] == 1 && was_en);
        assume(poly == POLY && residue == RES && value == 0);
    end

    // The later of the first slot clock and age floor(8d) always
    // belongs to the slot, even at the two extremes of sample phase.
    wire [31:0] inside_slot = slot > bit_lo ? slot : bit_lo;
    wire aligned = slot <= ((5*d) >> 9);
    always @(posedge clk) begin
        sync0 <= rxd;
        sync1 <= sync0;
        if (dm[0]) oe <= dv[0];
        if (pm[0]) txd <= pv[0];
        if (active) begin
            // Other receivers may ACK too. A single falling edge, at any
            // time or absent, includes delayed feedback from our own TXD.
            if (!sync1 && !done) assume(!sync0);
            age <= age + 1;
            if (tick) ticks <= ticks + 1;
            if (dm[0] && !dv[0]) done <= 1;
            if (done) active <= 0;
            if (ticks == 0) assert(step && data_bit);
            if (ticks == 1) assert(ok);
`ifndef INDUCT
            assert(inside_slot >= slot && inside_slot < slot + bit_lo);
            if (age == inside_slot) assert(dominant);
            if (aligned && age + ((d+255) >> 8) <= slot) assert(!oe);
            if (age >= slot + ((6*d) >> 8) && age <= slot + ((7*d) >> 8)
                && aligned) assert(dominant);
            if (done) begin
                assert(!oe);
                assert(age > inside_slot);
                if (aligned) assert(age > slot + ((7*d) >> 8));
                assert(age <= slot + ((14*d) >> 8));
            end
`endif
`ifdef EARLY
            if (age < slot) assert(!oe);
`endif
        end
    end

`ifdef INDUCT
    // Time left to the next tick in units of 1/256 clock. The high
    // bits count down, the low bits carry the fractional remainder.
    // can_slot.smt2 sums this recurrence over the ten intervals.
    reg [24:0] remaining;
    initial assume(remaining == fraction);
    always @(posedge clk) begin
        if (sync_prev && !sync1) remaining <= (half_tick - 1) << 8;
        else if (remaining < 256) remaining <= remaining + d - 256;
        else remaining <= remaining - 256;
    end
    always @(posedge clk) if (active) begin
        assert(ticks <= 11);
        assert(remaining == {div_cnt, div_frac} && remaining < d);
        assert(tick == (remaining < 256));
        assert(state[27:25] == 0 && !txd && !flip);
        assert(owner == 1 && control[18:16] == 1 && was_en);
        assert(poly == POLY && residue == RES);
        assert(done == (ticks == 11));
        assert(oe == (ticks >= 3 && ticks <= 10));
        if (ticks == 0) begin
            assert(tick && sync1 && sync_prev && cod_rx_run < 4 && remaining == fraction);
            assert(pc == 19 && value == 0);
        end else begin
            assert(value == RES);
            if (ticks == 1) assert(pc == 20);
            if (ticks == 2) assert(pc == 23);
            if (ticks >= 3 && ticks <= 10) assert(pc == 24);
        end
        assert(state[20:16] == ((ticks >= 3 && ticks <= 10) ? 10-ticks : 0));
        if (!done) assert(sync_prev || !sync1);
    end
`else
    // Fixed witnesses only. RXD sees our own low one clock after TXD.
    initial begin
        assume(sync0 && fraction == 0);
`ifdef EARLY
        assume(d == 12*256 && slot == 30);
`else
        assume(d == 3*256 && slot == 4);
`endif
    end
    reg feedback = 1;
    always @(posedge clk) begin
        feedback <= !dominant;
        assume(rxd == feedback);
        cover(active && done && !oe);
    end
`endif
endmodule
