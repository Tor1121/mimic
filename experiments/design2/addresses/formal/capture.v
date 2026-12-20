`default_nettype none
// Count strobes independently and check the queued words and remaining pairs.
// The host does not read the queue until after the last rising strobe.
module capture(input wire clk, input wire [31:0] pads, data, input wire [3:0] tx);
    reg active = 0;
    `ifdef EARLY
        wire joined = 0;
    `else
        (* anyconst *) reg joined;
    `endif
    `ifdef FIXED
        // Only the examples and the wrong threshold use a fixed period.
        reg [2:0] offset = 7;
        always @(posedge clk) if (active) offset <= offset + 1;
        wire [31:0] inputs = {pads[31:8], offset >= 2, pads[6:0]};
    `else
        wire [31:0] inputs = pads;
    `endif
    `include "program.vh"
    wire [3:0] depth = joined ? 8 : 4;
    wire [7:0] capacity = joined ? 144 : 80;
    wire strobe = inputs[7];
    wire [1:0] address = pads[3:2];
    reg [3:0] level = 0;
    wire [4:0] pc;
    wire [31:0] flags, x, y, isr, q, write_data, write_dir;
    wire take, save, stalled, flip;
    wire [15:0] divisor;
    wire [15:0] word = ROM[16*pc +: 16];
    `ifdef WIDE
        wire [15:0] op = pc == 2 ? (word + 16'd1) : word;
    `else
        wire [15:0] op = word;
    `endif
    `ifdef EARLY
        wire [31:0] cfg = EXECCTRL - 32'd1;
    `else
        wire [31:0] cfg = EXECCTRL;
    `endif
    mimic_sm recorder(
        .clk(clk), .rst_n(active), .en(1'b1), .restart(1'b0), .clkdiv_restart(1'b0),
        .pad_oe(8'd0), .cod_nrzi(1'b0), .cod_stuff(3'd0), .cod_idle(1'b0),
        .cod_manch(1'b0), .cod_lvl(1'b0), .mrx_valid(1'b0), .mrx_bit(1'b0),
        .force_valid(1'b0), .force_instr(16'd0),
        .cfg_clkdiv(CLKDIV), .cfg_execctrl(cfg), .cfg_shiftctrl(SHIFTCTRL),
        .cfg_pinctrl(PINCTRL), .cfg_extctrl(EXTCTRL), .cfg_wdt_limit(WDT_LIMIT),
        .pc_o(pc), .mem_instr(op), .pins(inputs), .irq(8'd0),
        .tx_empty(tx == 0), .tx_data(data), .tx_level(tx), .tx_pop(take),
        .rx_full(level == depth), .rx_level(level), .rx_push(save), .rx_data(q),
        .rxstall(stalled), .pins_mask(write_data), .dirs_mask(write_dir),
        .crc_send(1'b0), .crc_send_bit(1'b0), .pages_en(1'b0),
        .dbg_x(x), .dbg_y(y), .dbg_isr(isr), .dbg_state(flags),
        .div_cnt(divisor), .cod_tx_flip(flip)
    );

    reg [2:0] quiet = 5;
    reg second = 0;
    reg [1:0] pair = 0;
    reg [7:0] count = 0;
    reg overrun = 0;
    reg [4:0] fill = 0;
    reg [31:0] bits = 0;
    reg [3:0] phase = 0;
    wire request = !strobe && quiet != 0;
    always @(posedge clk) begin
        active <= 1;
        if (active) begin
            // At least six clocks high between requests. Keep each
            // address on the bus for the first two low clocks.
            if (request) assume(quiet == 6);
            if (second) assume(!strobe && address == pair);
            quiet <= !strobe ? 0 : (quiet == 6 ? 6 : quiet + 1);
            second <= request;
            if (request) begin
                pair <= address;
                if (count == capacity)
                    overrun <= 1;
                else begin
                    count <= count + 1;
                    assert(phase == 1);
                end
            end
            if (second && !overrun) begin
                fill <= fill + 1;
                bits <= {bits[29:0], pair};
            end
            if (save) begin
                assert(level < depth && fill == 16 && q == bits);
                level <= level + 1;
                fill <= 0;
                bits <= 0;
            end
            assert(pc == phase && phase <= 9);
            assert(!flip && divisor == 0 && flags[27:16] == 0);
            assert(write_data == 0 && write_dir == 0);
            assert(!take && !stalled && save == (phase == 7));
            assert(quiet <= 6 && (!second || quiet == 0));
            assert(level <= depth && fill <= 16 && count <= capacity);
            assert(count == {level,4'd0} + fill + (second && !overrun));
            assert(isr == bits && flags[5:0] == {fill,1'b0});
            assert(overrun == (phase == 9));
            if (quiet == 6)
                assert(phase == (overrun ? 9 : count == capacity ? 8 : 1));
            if (phase <= 8) assert(second == (phase == 2));
            `ifdef EXAMPLES
                cover(phase == 9 && count == 80);
                cover(phase == 9 && count == 144);
            `endif
            case (phase)
                0: begin
                    assert(quiet == 5 && fill == 0);
                    phase <= 1;
                end
                1: begin
                    assert(quiet >= 2 && fill < 16 && x == 15 - fill);
                    if (!strobe) phase <= 2;
                end
                2: begin
                    assert(fill < 16 && x == 15 - fill);
                    phase <= 3;
                end
                3: begin
                    assert(quiet == 0 && fill != 0 && x == 16 - fill);
                    if (strobe) phase <= 4;
                end
                4: begin
                    assert(quiet == 1 && fill != 0 && x == 16 - fill);
                    phase <= fill == 16 ? 5 : 1;
                end
                5: begin
                    assert(quiet == 2 && fill == 16);
                    phase <= 6;
                end
                6: begin
                    assert(quiet == 3 && fill == 16);
                    assert(y == (level == depth ? 0 : 32'hffffffff));
                    phase <= level == depth ? 8 : 7;
                end
                7: begin
                    assert(quiet == 4);
                    phase <= 0;
                end
                8: begin
                    assert(quiet >= 4 && count == capacity);
                    if (!strobe) phase <= 9;
                end
                9: assert(count == capacity);
            endcase
        end
    end
endmodule
