`default_nettype none
// One real clock in an arbitrary state of a running program.
// Compare it with either no step or a tick of the proved receiver.
module divider(input wire clk, input wire [15:0] pins);
    `include "line.vh"
    (* anyconst *) reg [15:0] whole;
    (* anyconst *) reg [7:0] fraction;
    (* anyconst *) reg [3:0] pad;
    `ifdef CAPTURE
        localparam ROM=BYTE_ROM, EXEC=BYTE_EXECCTRL, SHIFT=BYTE_SHIFTCTRL,
                   PIN=BYTE_PINCTRL, EXT=BYTE_EXTCTRL, LIMIT=BYTE_WDT_LIMIT;
        localparam LAST=8;
    `else
        localparam ROM=SUM_ROM, EXEC=SUM_EXECCTRL, SHIFT=SUM_SHIFTCTRL,
                   PIN=SUM_PINCTRL, EXT=SUM_EXTCTRL, LIMIT=SUM_WDT_LIMIT;
        localparam LAST=30;
    `endif
    wire [4:0] pc, refpc;
    wire [31:0] x, y, isr, osr, flags;
    wire [31:0] refx, refy, refi, refo, refstate;
    wire [15:0] left, refleft;
    wire [7:0] phase;
    wire [23:0] count, refcount;
    wire [31:0] selected = {26'd0, pins[pad], 5'd0};
    wire [31:0] exec_pins = (EXEC & 32'he0ffffff) | {4'd0, pad, 24'd0};
    wire [31:0] in_pins = (PIN & 32'hfff07fff) | {13'd0, pad, 15'd0};
    wire push, fire, refpush, reffire, step;
    wire [2:0] mask;
    wire [31:0] output_word, reference_word;
    wire [188:0] state = {pc, x, y, isr, osr, flags, count};
    wire [188:0] reference = {refpc, refx, refy, refi, refo, refstate, refcount};
    wire tick = left == 0;
    wire [8:0] total = {1'b0, phase} + {1'b0, fraction};

    mimic_sm chosen(
        .clk(clk), .rst_n(1'b1), .en(1'b1), .restart(1'b0),
        .clkdiv_restart(1'b0), .pad_oe(8'b0),
        .cod_nrzi(1'b0), .cod_stuff(3'd0), .cod_idle(1'b0), .cod_manch(1'b0),
        .cod_lvl(1'b0), .mrx_valid(1'b0), .mrx_bit(1'b0),
        .force_valid(1'b0), .force_instr(16'd0),
        .cfg_clkdiv({whole, fraction, 8'd0}), .cfg_execctrl(exec_pins),
        .cfg_shiftctrl(SHIFT), .cfg_pinctrl(in_pins),
        .cfg_extctrl(EXT), .cfg_wdt_limit(LIMIT),
        .pc_o(pc), .mem_instr(ROM[16*pc +: 16]), .pins({16'd0,pins}), .irq(8'd0),
        .tx_empty(1'b1), .tx_data(32'd0), .tx_level(4'd0),
        .rx_full(1'b0), .rx_level(4'd0), .rx_push(push), .rx_data(output_word),
        .crc_send(1'b0), .crc_send_bit(1'b0), .crc_step(step), .crc_pins_mask(mask),
        .pages_en(1'b0), .dbg_x(x), .dbg_y(y), .dbg_osr(osr), .dbg_isr(isr),
        .dbg_state(flags), .wdt_cnt(count), .div_cnt(left), .div_frac(phase), .wdt_fire(fire)
    );
    reference_sm one_tick(
        .clk(clk), .rst_n(1'b1), .en(1'b1), .restart(1'b0),
        .clkdiv_restart(1'b0), .pad_oe(8'b0),
        .cod_nrzi(1'b0), .cod_stuff(3'd0), .cod_idle(1'b0), .cod_manch(1'b0),
        .cod_lvl(1'b0), .mrx_valid(1'b0), .mrx_bit(1'b0),
        .force_valid(1'b0), .force_instr(16'd0),
        .cfg_clkdiv(32'h10000), .cfg_execctrl(EXEC),
        .cfg_shiftctrl(SHIFT), .cfg_pinctrl(PIN),
        .cfg_extctrl(EXT), .cfg_wdt_limit(LIMIT),
        .pc_o(refpc), .mem_instr(ROM[16*refpc +: 16]), .pins(selected), .irq(8'd0),
        .tx_empty(1'b1), .tx_data(32'd0), .tx_level(4'd0),
        .rx_full(1'b0), .rx_level(4'd0), .rx_push(refpush), .rx_data(reference_word),
        .crc_send(1'b0), .crc_send_bit(1'b0), .pages_en(1'b0),
        .dbg_x(refx), .dbg_y(refy), .dbg_osr(refo), .dbg_isr(refi),
        .dbg_state(refstate), .wdt_cnt(refcount), .div_cnt(refleft), .wdt_fire(reffire)
    );
    reg second = 0;
    always @(posedge clk) begin
        second <= 1;
        if (!second) begin
            assume(state == reference && refleft == 0);
            assume(flags[27:25] == 0 && pc <= LAST && whole != 0);
            assert(!step && mask == 0);
            assert(push == (tick && refpush));
            if (push) assert(output_word == reference_word);
            assert(fire == (tick && reffire));
        end else begin
            assert(flags[27:25] == 0 && pc <= LAST);
            if ($past(tick)) begin
                assert(state == reference);
                assert(phase == $past(total[7:0]));
                assert(left == whole - 16'd1 + $past(total[8]));
            end else begin
                assert(state == $past(state));
                assert(phase == $past(phase));
                assert(left == $past(left) - 16'd1);
            end
        end
    end
endmodule
