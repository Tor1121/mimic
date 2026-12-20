`default_nettype none
// Two ordinary state machines. Give the sender exactly one
// packet. The time of the command, the bit count and every bit are free.
module pace_check(input wire clk, input wire launch, input wire [31:0] word);
    `include "image.vh"
    reg run = 0, sent = 0, header = 1, driving = 0;
    reg [7:0] irq = 0;
    wire [4:0] mpc, tpc;
    wire [7:0] ms, mc, ts, tc;
    wire [31:0] pm, pv, dm, dv, state, count, osr, marks;
    wire pop;
    // One header, then exactly ceil(bit count / 16) payload words.
    // Data is available until the last word leaves the queue.
    reg [12:0] pending = 0;
    wire empty = !header && pending == 0;
    wire start = !sent && launch;
    wire [31:0] inputs = {8'd0, irq, 16'd0};
    wire [7:0] enables = {2'd0, {2{driving}}, 4'd0};
    `ifdef NO_SYNC
        wire [31:0] extension = TX_EXTCTRL & ~32'h2000;
    `else
        wire [31:0] extension = TX_EXTCTRL;
    `endif
    `ifdef NO_MANCHESTER
        wire manchester = 0;
    `else
        wire manchester = 1;
    `endif

    mimic_sm #(.SM_ID(1)) timer (
        .clk(clk), .rst_n(run), .en(run), .restart(1'b0), .clkdiv_restart(1'b0),
        .pad_oe(enables), .cod_nrzi(1'b0), .cod_stuff(3'd0), .cod_idle(1'b0),
        .cod_manch(manchester), .cod_lvl(1'b0), .mrx_valid(1'b0), .mrx_bit(1'b0),
        .force_valid(1'b0), .force_instr(16'd0), .pc_o(mpc),
        .cfg_clkdiv(MARK_CLKDIV), .cfg_execctrl(MARK_EXECCTRL),
        .cfg_shiftctrl(MARK_SHIFTCTRL), .cfg_pinctrl(MARK_PINCTRL),
        .cfg_extctrl(MARK_EXTCTRL), .cfg_wdt_limit(MARK_WDT_LIMIT),
        .mem_instr(MARK_ROM[16*mpc +: 16]), .pins(inputs), .irq(irq),
        .tx_empty(1'b1), .tx_data(32'd0), .tx_level(4'd0), .rx_full(1'b0),
        .rx_level(4'd0), .dbg_state(marks), .irq_set(ms), .irq_clr(mc), .crc_send(1'b0),
        .crc_send_bit(1'b0), .pages_en(1'b0)
    );

    mimic_sm #(.SM_ID(3)) sender (
        .clk(clk), .rst_n(run), .en(run), .restart(1'b0), .clkdiv_restart(1'b0),
        .pad_oe(enables), .cod_nrzi(1'b0), .cod_stuff(3'd0), .cod_idle(1'b0),
        .cod_manch(manchester), .cod_lvl(1'b0), .mrx_valid(1'b0), .mrx_bit(1'b0),
        .force_valid(1'b0), .force_instr(16'd0), .pc_o(tpc),
        .cfg_clkdiv(TX_CLKDIV), .cfg_execctrl(TX_EXECCTRL), .cfg_shiftctrl(TX_SHIFTCTRL),
        .cfg_pinctrl(TX_PINCTRL), .cfg_extctrl(extension), .cfg_wdt_limit(TX_WDT_LIMIT),
        .mem_instr(TX_ROM[16*tpc +: 16]), .pins(inputs), .irq(irq),
        .tx_empty(empty), .tx_data(word), .tx_level({3'd0, !empty}), .tx_pop(pop),
        .rx_full(1'b0), .rx_level(4'd0), .irq_set(ts), .irq_clr(tc),
        .crc_send(1'b0), .crc_send_bit(1'b0), .pages_en(1'b0),
        .dbg_state(state), .dbg_x(count), .dbg_osr(osr),
        .pins_mask(pm), .pins_val(pv), .dirs_mask(dm), .dirs_val(dv)
    );

    // Integer reference clock. Rounding 12/5 clocks per half bit gives
    // these five write positions in every group of twelve clocks.
    reg [3:0] offset = 10;
    wire tick = offset == 0 || offset == 2 || offset == 5 || offset == 7 || offset == 10;
    localparam FIRST=0, SECOND=1, HIGH=2, HOLD=3, LOW=4, RELEASE=5;
    reg [2:0] mode = FIRST, delay = 0;
    reg [5:0] age = 0;
    reg waiting = 0, complete = 0;
    reg [15:0] bits, remaining;
    reg [4:0] valid = 0;
    reg level;
    reg [1:0] words = 0;
    reg [3:0] tail = 0;
    wire [16:0] available = {pending,4'd0} + valid;
    wire [16:0] needed = {1'b0, remaining} + (mode == FIRST);
    always @(posedge clk) begin
        run <= 1;
        if (run) begin
            // Strengthen induction with the relation between the independent
            // queue and the hardware. The solver proves these relations too.
            assert(offset < 12 && mode <= RELEASE);
            assert(sent == (waiting || driving || complete));
            assert(irq[4] == (waiting && tpc == 0));
            assert(mpc == {4'd0,irq[7]} && marks[27:25] == 0);
            assert(marks[20:16] == (offset < 11 ? 10 - offset : 11));
            assert(state[27:25] == 0);
            if (tpc == 4) assert(state[20:16] <= 2);
            else if (tpc != 8) assert(state[20:16] == 0);
            if (!sent) assert(tpc == 0 && age == 0);
            if (complete) begin
                assert(!driving && !waiting && empty && !pop);
                assert(tpc == 10 || tpc == 11 || tpc == 0);
                if (tpc != 0) begin
                    assert(tail < 8);
                    tail <= tail + 1;
                end else assert(state[13:8] == 32);
            end else assert(tail == 0);
            if (waiting) assert(!driving && tpc <= 4);
            if (!complete) begin
                assert(valid <= 16);
                if (header) begin
                    assert(tpc == 0 && !sent && !driving && !waiting && valid == 0);
                    assert(pop && state[13:8] == 32);
                end else if (!driving && tpc <= 3) begin
                    assert(valid == 0 && pending == {1'b0, remaining[15:4]} + 1);
                    assert(tpc <= 3 && !driving && osr[15:0] == remaining);
                    assert(state[13:8] == 0);
                end else begin
                    // The upper half of the FIFO word is arbitrary. Only
                    // the bits left in the low half belong to the packet.
                    assert(((osr[15:0] ^ bits) & ((17'd1 << valid) - 1)) == 0);
                    assert(state[13:8] + valid == 16);
                    if (!driving) assert(tpc == 4 && valid == 16);
                    if (mode == FIRST || mode == SECOND) begin
                        assert(count == {16'd0,remaining});
                        // The last word may have up to 15 unused bits.
                        assert(available >= needed && available - needed < 16);
                    end else assert(empty && valid < 16);
                end
                if (driving) begin
                    assert(sent && !header && (valid != 0 || mode != FIRST));
                    case (mode)
                        FIRST: assert(tpc == 5);
                        SECOND: assert(tpc == 6);
                        HIGH: assert(tpc == 7);
                        HOLD: assert(tpc == 8 && state[20:16] == delay && delay >= 1 && delay <= 5);
                        LOW: assert(tpc == 8 && state[20:16] == 0);
                        RELEASE: assert(tpc == 9);
                    endcase
                end else begin
                    assert(mode == FIRST);
                end
            end
            offset <= offset == 11 ? 0 : offset + 1;
            irq <= (irq & ~(mc | tc)) | ms | ts | (start ? 8'h10 : 8'd0);
            assert((ms | mc) == (offset == 10 ? 8'h80 : 8'h00));
            if (start) begin
                sent <= 1;
                waiting <= 1;
            end
            if (waiting) begin
                age <= age + 1;
                assert(age < 48);
            end
            if (dm[4]) driving <= dv[4];
            if (!driving) begin
                assert(pm == 0);
                if (dm != 0) begin
                    assert(waiting && offset == 10 && dm == 32'h30 && dv[5:4] == 3);
                    waiting <= 0;
                end
            end else if (!tick) begin
                assert(pm == 0 && dm == 0);
            end else begin
                assert(dm == (mode == RELEASE ? 32'h30 : 0));
                assert(pm == (mode == HOLD || mode == RELEASE ? 0 : 32'h30));
                case (mode)
                    FIRST: begin
                        assert(valid != 0 && pv[5:4] == {bits[0], !bits[0]});
                        level <= bits[0];
                        bits <= bits >> 1;
                        valid <= valid - 1;
                        mode <= SECOND;
                    end
                    SECOND: begin
                        assert(pv[5:4] == {!level, level});
                        remaining <= remaining - 1;
                        mode <= remaining == 0 ? HIGH : FIRST;
                    end
                    HIGH: begin
                        assert(pv[5:4] == 1);
                        delay <= 5;
                        mode <= HOLD;
                    end
                    HOLD: begin
                        delay <= delay - 1;
                        if (delay == 1) mode <= LOW;
                    end
                    LOW: begin
                        assert(pv[5:4] == 0);
                        mode <= RELEASE;
                    end
                    RELEASE: begin
                        assert(dv[5:4] == 0);
                        complete <= 1;
                    end
                    default: assert(0);
                endcase
            end
            if (pop && !complete) begin
                if (header) begin
                    remaining <= word[15:0];
                    pending <= {1'b0, word[15:4]} + 1;
                    header <= 0;
                end else begin
                    assert(valid == 0 || (valid == 1 && driving && tick && mode == FIRST));
                    assert(pending != 0);
                    pending <= pending - 1;
                    bits <= word[15:0];
                    valid <= 16;
                    if (words != 3) words <= words + 1;
                end
            end
            cover(complete && tpc == 0 && words >= 2 && valid == 15);
            cover(complete && tpc == 0 && valid == 0);
        end
    end
endmodule
