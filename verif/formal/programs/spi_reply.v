`default_nettype none
module spi_reply(input wire clk, input wire sck, input wire mosi,
                 input wire [7:0] tx, input wire empty);
    `include "image.vh"
    reg [2:0] boot = 0;
    wire selected = boot == 5;
    reg [2:0] sync0 = 4, sync1 = 4;
    reg oe = 0, miso = 0;
    wire [31:0] pm, pv, dm, dv, state, x, y, osr;
    wire [4:0] pc;
    wire [15:0] div_cnt;
    wire [23:0] wdt_cnt;
    wire pop;
    always @(posedge clk) begin
        if (!selected) boot <= boot + 1;
        sync0 <= {!selected,sck,mosi};
        sync1 <= sync0;
        if (pm[3]) miso <= pv[3];
        if (dm[3]) oe <= dv[3];
    end
    mimic_sm dut (
        .clk(clk), .rst_n(boot != 0), .en(boot != 0), .restart(1'b0), .clkdiv_restart(1'b0),
        .pad_oe({4'd0,oe,3'd0}), .cod_nrzi(1'b0), .cod_stuff(3'd0), .cod_idle(1'b0),
        .cod_manch(1'b0), .cod_lvl(1'b0), .mrx_valid(1'b0), .mrx_bit(1'b0),
        .force_valid(1'b0), .force_instr(16'd0), .cfg_clkdiv(CLKDIV),
        .cfg_execctrl(EXECCTRL), .cfg_shiftctrl(SHIFTCTRL),
        .cfg_pinctrl(PINCTRL), .cfg_extctrl(EXTCTRL), .cfg_wdt_limit(24'd0),
        .pc_o(pc), .mem_instr(ROM[16*pc +: 16]), .pins({29'd0,sync1}),
        .irq(8'd0), .tx_empty(empty), .tx_data({tx,24'd0}), .tx_level(4'd0),
        .tx_pop(pop), .rx_full(1'b0), .rx_level(4'd0), .crc_send(1'b0),
        .crc_send_bit(1'b0), .pages_en(1'b0), .pins_val(pv), .pins_mask(pm),
        .dirs_val(dv), .dirs_mask(dm), .dbg_state(state), .dbg_x(x), .dbg_y(y),
        .dbg_osr(osr), .div_cnt(div_cnt), .wdt_cnt(wdt_cnt)
    );

    // Count samples on the raw wire. Check MISO *before* the update at
    // each rising edge, including a rise racing a watchdog detour.
    reg prev = 0, initial_low = 1;
    reg [3:0] width = 0, period = 0;
    reg [2:0] index = 0;
    wire rise = !prev && sck;
`ifdef FAST
    localparam BOUNDARY = 12;
`elsif SHORT
    localparam BOUNDARY = 13;
`else
    localparam BOUNDARY = 14;
`endif
    wire ready = initial_low ? width >= 11 :
                 width >= 6 && (index != 0 || period >= BOUNDARY);
    reg pending = 1;
    reg [31:0] expected = 0;
    always @(posedge clk) begin
        if (!selected) assume(!sck);
        else begin
            prev <= sck;
            if (prev != sck) width <= 1;
            else if (width < 15) width <= width + 1;
            if (rise) begin
                assume(ready);
                initial_low <= 0;
                period <= 1;
                index <= index + 1;
                expected <= expected << 1;
                if (index == 7) pending <= 1;
            end else if (period < 15) period <= period + 1;
            if (prev && !sck) assume(width >= 6);
            if (pc == PULL) begin
                assert(pending && !rise);
                expected <= empty ? 32'hffffffff : {tx,24'd0};
                pending <= 0;
            end
            assert(pop == (pc == PULL && !empty));
            if (!prev && ready) begin
                assert(!pending && oe && miso == expected[31]);
                cover(!initial_low && index == 0 && width == 8 && period == 14 && miso && !$past(miso));
                cover(index == 1 && width == 6 && miso && !$past(miso));
            end
        end
    end
`ifdef EXAMPLE
    // Pick reproducible pauses only for covers and failing copies.
    // The proof does not restrict the data or select these durations.
    reg [7:0] elapsed = 0;
    (* anyconst *) reg first_pause;
    localparam EIGHTH = BOUNDARY == 12 ? 117 : 116;
    always @(posedge clk) if (selected) begin
        elapsed <= elapsed + 1;
        assume(!empty);
`ifdef MUTATE
        assume(tx == 8'haa);
        assume(sck == ((elapsed >= 27 && elapsed < 33) || elapsed >= 39));
`else
        if (first_pause && BOUNDARY == 14) begin
            // Pause high over the falling WAIT's watchdog.
            assume(tx == 8'h40);
            assume(sck == ((elapsed >= 18 && elapsed < 40) || elapsed >= 46));
        end else begin
            // Delay the eighth rise by 14 or 15 clocks.
            assume(tx == (elapsed < 112 ? 8'haa : 8'hff));
            if (elapsed < 102)
                assume(sck == (elapsed >= 18 && elapsed % 12 >= 6));
            else
                assume(sck == ((elapsed >= EIGHTH && elapsed < EIGHTH+6) ||
                               elapsed >= EIGHTH + BOUNDARY));
        end
`endif
    end
`endif
`ifdef INDUCT
    // A long pause can stay in either WAIT or revisit the watchdog.
    always @(posedge clk) if (selected) begin
        assert(state[27:25] == 0 && state[20:16] == 0 && div_cnt == 0 && wdt_cnt <= 16);
        if (!prev && ready) begin
            assert(pc == 7 || pc == 8 || pc == 16 || pc == 17 || pc == 18);
            assert(pc == 7 || y == 1);
            assert(x == 7-index && osr == expected);
        end
        if (prev && width >= 12) begin
            assert(!initial_low && !pending && oe && y == 0);
            assert(pc == 15 || pc == 16 || pc == 17);
            assert(x == 7-index && osr == expected);
        end
    end
`endif
endmodule
