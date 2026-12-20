`default_nettype none
// A word can arrive in any clock with room. Data at each pop is free.
// Nobody else can remove a word. Once the start bit goes out, neither
// the data nor the clock of the sender depends on another arrival.
module lanes(input wire clk, input wire offer, input wire [31:0] word);
    `include "program.vh"
    (* anyconst *) reg [3:0] first;
    (* anyconst *) reg [4:0] count;
    (* anyconst *) reg [15:0] whole;
    (* anyconst *) reg [1:0] quarter;
    // The host can preload any number of words before enabling the machine.
    (* anyconst *) reg [3:0] preloaded;
    reg reset_done = 0;
    reg [3:0] level = 0;
    wire put = offer && level < 8;
    wire pop, stalled, pending_flip;
    wire [4:0] pc;
    wire [31:0] x, osr, flags, mask, values, directions;
    wire [15:0] remaining;
    wire [7:0] phase;
    wire [15:0] instruction = ROM[16*pc +: 16];
    `ifdef SHIFT
        wire [15:0] op = pc == 7 ? 16'h6308 : instruction; // take eight instead of sixteen
    `else
        wire [15:0] op = instruction;
    `endif
    `ifdef EARLY
        wire [31:0] settings = EXECCTRL - 1; // proceed with just two words after the first
    `else
        wire [31:0] settings = EXECCTRL;
    `endif
    wire [31:0] selected = {7'd0, count, 16'd0, first};
    wire [31:0] divider = {whole, quarter, 14'd0};
    mimic_sm sender(
        .clk(clk), .rst_n(reset_done), .en(1'b1), .restart(1'b0), .clkdiv_restart(1'b0),
        .pad_oe(8'hff), .cod_nrzi(1'b0), .cod_stuff(3'd0), .cod_idle(1'b0),
        .cod_manch(1'b0), .cod_lvl(1'b0), .mrx_valid(1'b0), .mrx_bit(1'b0),
        .force_valid(1'b0), .force_instr(16'd0),
        .cfg_clkdiv(divider), .cfg_execctrl(settings), .cfg_shiftctrl(SHIFTCTRL),
        .cfg_pinctrl(selected), .cfg_extctrl(EXTCTRL), .cfg_wdt_limit(WDT_LIMIT),
        .pc_o(pc), .mem_instr(op), .pins(32'd0), .irq(8'd0),
        .tx_empty(level == 0), .tx_data(word), .tx_level(level), .tx_pop(pop),
        .rx_full(1'b0), .rx_level(4'd0), .pins_val(values), .pins_mask(mask),
        .dirs_mask(directions), .txstall(stalled),
        .crc_send(1'b0), .crc_send_bit(1'b0), .pages_en(1'b0),
        .dbg_x(x), .dbg_osr(osr), .dbg_state(flags), .div_cnt(remaining), .div_frac(phase), .cod_tx_flip(pending_flip)
    );

    // A tick takes whole or whole+1 clocks. The four carries sum to
    // quarter for every starting phase. Four ticks always take exactly
    // 4*whole+quarter clocks, even on the fractional divider.
    reg [15:0] left = 0;
    reg [1:0] part = 0;
    wire [2:0] s1 = {1'b0,part} + quarter;
    wire [2:0] s2 = {1'b0,s1[1:0]} + quarter;
    wire [2:0] s3 = {1'b0,s2[1:0]} + quarter;
    wire [2:0] s4 = {1'b0,s3[1:0]} + quarter;
    wire [2:0] carries = {2'd0,s1[2]} + s2[2] + s3[2] + s4[2];
    wire tick = left == 0;
    reg [3:0] slot = 0;
    reg [1:0] delay = 0;
    reg ready = 0, valid = 0, upper = 0;
    reg [31:0] held;
    wire act = tick && delay == 0;
    wire data_bit = slot >= 6;
    wire send = act && data_bit;
    wire fetch = tick && (!valid || (send && upper)) && level != 0;
    wire [31:0] window = ((32'd1 << count) - 1) << first;
    wire [15:0] sample = upper ? held[31:16] : held[15:0];
    wire [31:0] expected = slot == 0 ? window : slot == 5 ? 0 :
                           ({16'd0, sample} << first) & window;
    reg late = 0, finished = 0;
    always @(posedge clk) begin
        assume(count != 0 && {1'b0,count} + first <= 16);
        assume(whole != 0 && (whole != 65535 || quarter == 0));
        assume(preloaded <= 8);
        reset_done <= 1;
        if (!reset_done) level <= preloaded;
        if (reset_done) begin
            assert(level <= 8);
            assert(!pending_flip);
            assert(pc == slot && slot <= 13);
            assert(flags[27:25] == 0 && flags[20:16] == delay);
            assert(left == remaining && phase == {part,6'd0});
            assert(s4[1:0] == part && carries == quarter);
            assert(flags[13:8] == (!valid ? 32 : upper ? 16 : 0));
            assert(upper == (data_bit && slot[0]));
            if (valid) assert(osr == (upper ? held >> 16 : held));
            if (slot >= 2) assert(valid);
            if (slot >= 1 && slot <= 5) assert(delay == 0);
            if (slot == 3) begin
                assert(x == (ready ? 0 : 32'hffffffff));
                if (ready) assert(level >= 3);
            end
            if (slot >= 5 && slot <= 7) assert(level >= 3);
            if (slot == 8 || slot == 9) assert(level >= 2);
            if (slot == 10 || slot == 11) assert(level >= 1);
            assert(directions == 0);
            assert(pop == fetch);
            assert(!stalled || slot == 1);
            if (act && (slot == 0 || slot >= 5)) begin
                assert(mask == window);
                assert(values == expected);
            end else assert(mask == 0);
            level <= level + put - fetch;
            if (tick) begin
                left <= whole - 1 + s1[2];
                part <= s1[1:0];
            end else left <= left - 1;
            if (send) begin
                upper <= !upper;
                if (upper) valid <= 0;
            end
            if (fetch) begin
                held <= word;
                valid <= 1;
            end
            if (tick && !act) delay <= delay - 1;
            if (act) begin
                case (slot)
                    0: slot <= 1;
                    1: if (valid || level != 0) slot <= 2;
                       else finished <= 0;
                    2: begin
                        ready <= level >= 3;
                        slot <= 3;
                    end
                    3: slot <= ready ? 5 : 4;
                    4: begin
                        late <= 1;
                        finished <= 0;
                        slot <= 2;
                    end
                    default: begin
                        delay <= 3;
                        slot <= slot == 13 ? 0 : slot + 1;
                        if (slot == 13) finished <= 1;
                    end
                endcase
            end
            cover(act && slot == 5 && late && quarter != 0 && count == 16);
            cover(send && slot == 13 && finished && count == 16 && preloaded == 8 &&
                  whole == 1 && quarter == 0 && !offer);
        end
    end
endmodule
