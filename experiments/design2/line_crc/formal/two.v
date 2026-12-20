`default_nettype none
// Keep the input free on every clock, including the edge at the
// timeout. Assume enough space for each push and a divider of one.
module two(input wire clk, input wire line);
    `include "line.vh"
    reg reset_done = 0, commanded = 0, running = 0;
    wire [31:0] pads = {26'd0, line, 5'd0};
    wire [4:0] a, b;
    wire [31:0] ax, ay, by, bx, ao, ai, bi, ast, bst;
    wire [23:0] aw, bw;
    wire [15:0] adiv, bdiv;
    wire ap, bp, ac, bc, atime, btime;
    wire [2:0] am, bm;
    wire [31:0] av, bv;
    wire [15:0] calc = SUM_ROM[16*a +: 16];
    wire [15:0] receive = BYTE_ROM[16*b +: 16];

    `ifdef TAP
        // Copy the lowest bit without first inverting it.
        wire [15:0] op = a == 15 ? 16'ha0e7 : calc;
    `else
        wire [15:0] op = calc;
    `endif
    `ifdef SKEW
        // Remove the one tick delay on SET Y before IN.
        wire [15:0] other = b == 6 ? receive & 16'hfeff : receive;
    `else
        wire [15:0] other = receive;
    `endif
    mimic_sm checker_sm (
        .clk(clk), .rst_n(reset_done), .en(running), .restart(1'b0),
        .clkdiv_restart(1'b0), .pad_oe(8'd0),
        .cod_nrzi(1'b0), .cod_stuff(3'd0), .cod_idle(1'b0), .cod_manch(1'b0),
        .cod_lvl(1'b0), .mrx_valid(1'b0), .mrx_bit(1'b0),
        .force_valid(reset_done && !commanded), .force_instr(16'd3),
        .cfg_clkdiv(SUM_CLKDIV), .cfg_execctrl(SUM_EXECCTRL),
        .cfg_shiftctrl(SUM_SHIFTCTRL), .cfg_pinctrl(SUM_PINCTRL),
        .cfg_extctrl(SUM_EXTCTRL), .cfg_wdt_limit(SUM_WDT_LIMIT),
        .pc_o(a), .mem_instr(op), .pins(pads), .irq(8'd0),
        .tx_empty(1'b1), .tx_data(32'd0), .tx_level(4'd0),
        .rx_full(1'b0), .rx_level(4'd0), .rx_push(ap), .rx_data(av),
        .crc_send(1'b0), .crc_send_bit(1'b0), .crc_step(ac), .crc_pins_mask(am),
        .pages_en(1'b0), .dbg_x(ax), .dbg_y(ay), .dbg_osr(ao),
        .dbg_isr(ai), .dbg_state(ast), .wdt_cnt(aw), .div_cnt(adiv), .wdt_fire(atime)
    );
    capture_sm reader_sm (
        .clk(clk), .rst_n(reset_done), .en(running), .restart(1'b0),
        .clkdiv_restart(1'b0), .pad_oe(8'd0),
        .cod_nrzi(1'b0), .cod_stuff(3'd0), .cod_idle(1'b0), .cod_manch(1'b0),
        .cod_lvl(1'b0), .mrx_valid(1'b0), .mrx_bit(1'b0),
        .force_valid(reset_done && !commanded), .force_instr(16'd3),
        .cfg_clkdiv(BYTE_CLKDIV), .cfg_execctrl(BYTE_EXECCTRL),
        .cfg_shiftctrl(BYTE_SHIFTCTRL), .cfg_pinctrl(BYTE_PINCTRL),
        .cfg_extctrl(BYTE_EXTCTRL), .cfg_wdt_limit(BYTE_WDT_LIMIT),
        .pc_o(b), .mem_instr(other), .pins(pads), .irq(8'd0),
        .tx_empty(1'b1), .tx_data(32'd0), .tx_level(4'd0),
        .rx_full(1'b0), .rx_level(4'd0), .rx_push(bp), .rx_data(bv),
        .crc_send(1'b0), .crc_send_bit(1'b0), .crc_step(bc), .crc_pins_mask(bm),
        .pages_en(1'b0), .dbg_x(bx), .dbg_y(by),
        .dbg_isr(bi), .dbg_state(bst), .wdt_cnt(bw), .div_cnt(bdiv), .wdt_fire(btime)
    );

    localparam SEED=0, MASK=1, CLEAR=2, WAITING=3, LEAD=4, BIT=5,
               QUIET=6, COPY=7, TELL=8;
    reg [3:0] mode = SEED;
    reg [5:0] count = 0;
    reg [2:0] number = 0;
    reg [10:0] silence = 0;
    reg [15:0] remainder = 16'hffff;
    reg [7:0] data = 0;
    reg started = 0;
    wire [7:0] shifted = {line, data[7:1]};
    wire [4:0] da = ast[20:16], db = bst[20:16];
    wire sample = mode == BIT && count == 2;
    wire take = sample && number == 7;
    wire [2:0] accepted = number + (mode == BIT && count > 2);
    wire [7:0] unfilled = data << accepted;
    wire timeout = mode == WAITING && silence == 1024 && line;

    always @(posedge clk) begin
        reset_done <= 1;
        commanded <= reset_done;
        running <= commanded;
        if (running) begin
            assert(reset_done && commanded);
            assert(mode <= TELL);
            assert(ast[27:25] == 0 && bst[27:25] == 0);
            assert(!ac && !bc && am == 0 && bm == 0);
            assert(adiv == 0 && bdiv == 0);
            assert(silence <= 1024 && aw == silence && bw == silence);
            if (mode != WAITING) assert(silence == 0);
            assert(atime == timeout && btime == timeout);
            assert(ap == (mode == TELL));
            assert(bp == (mode == TELL || take));
            if (mode != BIT) assert(number == 0 && data == 0);
            if (mode != BIT && mode != LEAD) assert(count == 0);
            if (mode != TELL) begin
                assert(bi == {data,24'b0});
                assert(bst[5:0] == accepted);
                assert(unfilled == 0);
            end
            if (mode == WAITING || mode == LEAD || mode == QUIET ||
                mode == COPY || mode == TELL) begin
                assert(ao == remainder);
                if (mode != LEAD || count <= 32) assert(ay == (started ? 32'hffffffff : 0));
                assert(by == started);
            end
            case (mode)
                SEED: begin
                    assert(a == 3 && b == 3 && da == 0 && db == 0);
                    mode <= MASK;
                end
                MASK: begin
                    assert(a == 4 && b == 4 && da == 0 && db == 2);
                    assert(ao == 32'hffffffff);
                    mode <= CLEAR;
                end
                CLEAR: begin
                    assert(a == 5 && b == 4 && da == 0 && db == 1);
                    assert(ao == 16'hffff && by == 0);
                    remainder <= 16'hffff;
                    started <= 0;
                    mode <= WAITING;
                end
                WAITING: begin
                    assert(a == 6 && b == 4 && da == 0 && db == 0);
                    if (!line) begin
                        silence <= 0;
                        count <= 1;
                        mode <= LEAD;
                    end else if (timeout) begin
                        silence <= 0;
                        mode <= QUIET;
                    end else silence <= silence + 1;
                end
                LEAD: begin
                    assert(count >= 1 && count <= 45);
                    if (count <= 32) begin
                        assert(a == 7 && b == 5 && da == 32-count && db == 32-count);
                    end else begin
                        assert(a == 8 && b == 6 && da == 46-count && db == 46-count);
                        assert(ay == 7 && bx == 7);
                    end
                    if (count == 45) begin
                        count <= 0;
                        mode <= BIT;
                    end else count <= count + 1;
                end
                BIT: begin
                    assert(count <= 31);
                    if (count <= 19) assert(ay == 7-number);
                    else assert(ay == 32'd6-number);
                    if (count <= 3) assert(bx == 7-number);
                    else assert(bx == 32'd6-number);
                    if (count >= 1) assert(by == 1);
                    if (count == 0) begin
                        assert(a == 8 && b == 6 && da == 0 && db == 0);
                    end
                    if (count == 1 || count == 2) begin
                        assert(b == 7 && db == 2-count && da == 0);
                        assert(ax == remainder[0] && ao == (remainder >> 1));
                        if (count == 1) assert(a == 9);
                        else assert(a == (ax ? 10 : 13));
                    end
                    if (count == 3) assert(b == 8 && db == 0);
                    if (count >= 4) assert(b == (number == 7 ? 4 : 6) && db == 32-count);
                    if (count == 19) assert(a == 30 && da == 0);
                    if (count >= 20) assert(a == (number == 7 ? 6 : 8) && da == 32-count);
                    if (count == 0 || count >= 19) assert(ao == remainder);
                    if (sample) begin
                        remainder <= (remainder >> 1) ^ (line ^ remainder[0] ? 16'ha001 : 0);
                        if (take) assert(bv == {shifted,24'b0});
                        data <= take ? 0 : shifted;
                    end
                    if (count == 31) begin
                        count <= 0;
                        number <= number + 1;
                        if (number == 7) begin
                            started <= 1;
                            mode <= WAITING;
                        end
                    end else count <= count + 1;
                end
                QUIET: begin
                    assert(a == 0 && b == 0 && da == 0 && db == 0);
                    mode <= started ? COPY : WAITING;
                end
                COPY: begin
                    assert(a == 1 && b == 1 && da == 0 && db == 0);
                    mode <= TELL;
                end
                TELL: begin
                    assert(a == 2 && b == 2 && da == 0 && db == 0);
                    assert(ai == remainder && av == remainder);
                    assert(bi == 32'hffffffff && bv == 32'hffffffff);
                    mode <= SEED;
                end
            endcase
            cover(take && shifted == 8'h35);
            cover(mode == TELL && av == 0);
            cover(mode == TELL && av != 0);
        end
    end
endmodule
