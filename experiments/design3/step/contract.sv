// SPDX-License-Identifier: Apache-2.0
// Additional contract adapted from verif/formal/program/reference.sv at
// 21c88f7e7f1ed4f8cab09aa5172944507686d4cf. Original test unchanged.
// One system clock of one machine. Independent inputs are architectural
// state, configuration words and environment observations, never RTL decode.
// RP2040 datasheet 576cee3-clean, chapter 3. See also docs/isa.md.
// Output values for writes with a zero mask and inactive latches don't matter.
module step_contract (
    input [1:0] id,
    input [31:0] clkdiv, execctrl, shiftctrl, pinctrl,
    input enabled, restart, restart_div, inject, direct, combined_mov, no_delay,
    input [15:0] immediate,
    // Saved raw write before selecting the pins. Bit 34 marks a live
    // write, 33 selects directions, 32 selects the SET map.
    input [34:0] saved,
    output reg [34:0] next_saved,
    input [15:0] injected, fetched,
    input [31:0] pins, tx_word,
    input [3:0] tx_level, rx_level,
    input [7:0] irq, other_sets, other_clears,
    input [31:0] x, y, isr, osr,
    input [5:0] ni, no,
    input [4:0] pc, delay,
    input waiting, pending, forced,
    input [15:0] latch,
    input [15:0] remaining,
    input [7:0] fraction,

    output reg [31:0] new_x, new_y, new_isr, new_osr,
    output reg [5:0] new_ni, new_no,
    output reg [4:0] new_pc, new_delay,
    output reg new_waiting, new_pending, new_forced,
    output reg [15:0] new_latch, new_remaining,
    output reg [7:0] new_fraction,
    output reg [31:0] levels, directions, level_mask, dir_mask,
    output reg push, pop, stall, rx_stall, tx_stall,
    output reg [31:0] pushed,
    output reg [7:0] raise_irq, clear_irq,
    output [7:0] new_irq,
    output tick, issue,
    output [15:0] instruction
);
    function automatic [5:0] count(input [4:0] raw);
        count = raw == 0 ? 6'd32 : {1'b0, raw};
    endfunction
    function automatic [5:0] sat(input [6:0] n);
        sat = n > 32 ? 6'd32 : n[5:0];
    endfunction
    function automatic [31:0] mask(input [5:0] n);
        mask = (32'b1 << n) - 1;
    endfunction
    function automatic [31:0] rotate(input [31:0] data, input [4:0] base);
        rotate = (data << base) | (data >> (32-base));
    endfunction

    // 3.5.5. The divider runs even while the machine is disabled.
    wire [8:0] sum = {1'b0,fraction} + clkdiv[15:8];
    wire pulse = remaining == 0;
    // 'inject' queues a word. 'direct' consumes this very slot.
    // A queued forced instruction runs independently of the divider.
    wire [15:0] background = pending ? latch : fetched;
    assign tick = direct || forced || (enabled && pulse);
    assign issue = tick && (direct || forced || delay == 0);
    assign instruction = direct ? immediate : background;
    wire [2:0] op = instruction[15:13];
    wire [4:0] timing = instruction[12:8];
    wire [7:0] arg = instruction[7:0];
    wire [2:0] field = arg[7:5];
    wire [4:0] literal = arg[4:0];
    wire [5:0] n = count(literal);

    // 3.5.1, 3.5.6 and 3.7. The three pin groups can wrap independently.
    wire [2:0] sc = pinctrl[31:29] > 5 ? 3'd5 : pinctrl[31:29];
    wire [2:0] dc = 3'd5 - sc;
    wire optional_side = execctrl[30];
    wire [2:0] side_width = sc == 0 ? 3'd0 : sc - optional_side;
    wire [31:0] side_mask = rotate(mask({3'b0,side_width}),pinctrl[14:10]);
    wire [31:0] side_value = rotate({27'b0,timing} >> dc,pinctrl[14:10]);
    wire [2:0] set_width = pinctrl[28:26] > 5 ? 3'd5 : pinctrl[28:26];
    wire [5:0] out_width = pinctrl[25:20] > 32 ? 6'd32 : pinctrl[25:20];
    wire [4:0] base = op == 7 ? pinctrl[9:5] : pinctrl[4:0];
    wire [31:0] writes = rotate(mask(op == 7 ? {3'b0,set_width} : out_width),base);
    wire [4:0] prior_base = saved[32] ? pinctrl[9:5] : pinctrl[4:0];
    wire [5:0] prior_count = saved[32] ? {3'b0,set_width} : out_width;
    wire [31:0] prior_mask = rotate(mask(prior_count),prior_base);
    wire [31:0] prior_value = rotate(saved[31:0],prior_base);
    wire [31:0] mapped = {pins,pins} >> pinctrl[19:15];
    wire [4:0] jump_pin = execctrl[28:24];
    wire [4:0] wait_pin = jump_pin + arg[1:0]; // WAIT JMPPIN extension

    // 3.5.3 and docs/isa.md rule 8 (both joined).
    wire full = shiftctrl[30] || rx_level == (shiftctrl[31] ? 8 : 4);
    wire empty = tx_level == 0;
    wire status = (execctrl[4] ? rx_level : tx_level) < execctrl[3:0];
    wire [5:0] pull_at = count(shiftctrl[29:25]);
    wire [5:0] push_at = count(shiftctrl[24:20]);
    wire autopull = shiftctrl[17];
    wire autopush = shiftctrl[16];
    wire [2:0] flag = {arg[2], (arg[1:0] + (arg[4] ? id : 2'b0))};
    // Simultaneous set wins, docs/isa.md rule 5.
    assign new_irq = (irq & ~(clear_irq | other_clears)) | raise_irq | other_sets;

    reg [31:0] source, data;
    reg take, condition, write_level, write_dir, accept;
    wire retry = waiting && !direct;
    integer bitnum;
    always @* begin
        case (op == 2 ? field : arg[2:0])
            0: source = mapped;
            1: source = x;
            2: source = y;
            5: source = {32{status}}; // IN STATUS extension
            6: source = isr;
            7: source = osr;
            default: source = 0; // NULL and reserved source 4
        endcase
        case (field)
            0: take = 1;
            1: take = x == 0;
            2: take = x != 0;
            3: take = y == 0;
            4: take = y != 0;
            5: take = x != y;
            6: take = pins[jump_pin];
            7: take = no < pull_at;
        endcase
        case (arg[6:5])
            0: condition = pins[literal];
            1: condition = mapped[literal];
            2: condition = irq[flag];
            3: condition = pins[wait_pin];
        endcase

        new_remaining = remaining - 1'b1;
        new_fraction = fraction;
        if (pulse) begin
            new_remaining = clkdiv[31:16] - 16'd1 + sum[8];
            new_fraction = sum[7:0];
        end
        if (restart_div) begin
            new_remaining = 0;
            new_fraction = 0;
        end

        new_x = x; new_y = y; new_isr = isr; new_osr = osr;
        new_ni = ni; new_no = no; new_pc = pc; new_delay = delay;
        new_waiting = waiting; new_pending = pending;
        new_forced = forced; new_latch = latch;
        levels = 0; directions = 0; level_mask = 0; dir_mask = 0;
        next_saved = execctrl[17] ? saved : 35'd0;
        accept = 0;
        // Replay the old claim, including during a delay or disable.
        // A new completed write replaces the entire claim below.
        if (execctrl[17] && saved[34]) begin
            if (saved[33]) begin dir_mask = prior_mask; directions = prior_value; end
            else begin level_mask = prior_mask; levels = prior_value; end
        end
        raise_irq = 0; clear_irq = 0;
        push = 0; pop = 0; pushed = 0;
        stall = 0; rx_stall = 0; tx_stall = 0;
        data = 0; write_level = 0; write_dir = 0;

        if (tick && !issue) new_delay = delay - 1'b1;
        if (issue) begin
            // 3.5.2, 3.5.7. Explicit writes to PC override both rules.
            if (!pending && !direct)
                new_pc = pc == execctrl[16:12] ? execctrl[11:7] : pc + 1'b1;
            new_pending = 0;
            new_forced = 0;
            new_waiting = 0;
            new_delay = direct || (forced && no_delay) ? 0 : timing & (5'h1f >> sc);
            case (op)
                0: begin // JMP
                    if (take) new_pc = literal;
                    if (field == 2) new_x = x - 1'b1;
                    if (field == 4) new_y = y - 1'b1;
                end
                1: begin // WAIT
                    stall = condition != arg[7];
                    if (!stall && arg[7:5] == 6) clear_irq[flag] = 1;
                end
                2: begin // IN. A blocked autopush samples again on retry.
                    new_isr = shiftctrl[18]
                        ? (isr >> n) | (source << (32-n))
                        : (isr << n) | (source & mask(n));
                    new_ni = sat({1'b0,ni} + n);
                    if (autopush && new_ni >= push_at) begin
                        stall = full;
                        rx_stall = full;
                        push = !full;
                        pushed = new_isr;
                        new_isr = full ? isr : 0;
                        new_ni = full ? ni : 0;
                    end
                end
                3: begin // OUT
                    stall = autopull && no >= pull_at;
                    tx_stall = stall && empty;
                    if (!stall) begin
                        data = shiftctrl[19] ? osr & mask(n) : osr >> (32-n);
                        new_osr = shiftctrl[19] ? osr >> n : osr << n;
                        new_no = sat({1'b0,no} + n);
                        case (field)
                            0: write_level = 1;
                            1: new_x = data;
                            2: new_y = data;
                            4: write_dir = 1;
                            5: new_pc = data[4:0];
                            6: begin new_isr = data; new_ni = n; end
                            7: begin new_pending = 1; new_latch = data[15:0]; new_delay = 0; end
                        endcase
                    end
                end
                4: if (literal == 0) begin // indexed FIFO words are NOPs
                    if (!arg[7]) begin // PUSH
                        if (!arg[6] || ni >= push_at) begin
                            stall = arg[5] && full;
                            rx_stall = full;
                            push = !full;
                            pushed = isr;
                            if (!stall) begin new_isr = 0; new_ni = 0; end
                        end
                    end else if ((!arg[6] || no >= pull_at) &&
                                 !(autopull && no == 0)) begin // PULL
                        stall = arg[5] && empty;
                        // Measured 2026-12-22 (verif/silicon/pio_txstall.py).
                        // Table 370 omits nonblocking PULL on an empty queue.
                        tx_stall = empty;
                        pop = !empty;
                        if (!stall) begin
                            new_osr = empty ? x : tx_word;
                            new_no = 0;
                        end
                    end
                end
                5: begin // MOV, including selectable reserved operation 3.
                    data = source;
                    if (arg[4:3] == 1) data = ~source;
                    if (arg[4:3] == 2)
                        for (bitnum=0; bitnum<32; bitnum=bitnum+1)
                            data[bitnum] = source[31-bitnum];
                    if (arg[4:3] == 3 && combined_mov)
                        for (bitnum=0; bitnum<32; bitnum=bitnum+1)
                            data[bitnum] = !source[31-bitnum];
                    case (field)
                        0: write_level = 1;
                        1: new_x = data;
                        2: new_y = data;
                        3: write_dir = 1; // MOV PINDIRS extension
                        4: begin new_pending = 1; new_latch = data[15:0]; new_delay = 0; end
                        5: new_pc = data[4:0];
                        6: begin new_isr = data; new_ni = 0; end
                        7: begin new_osr = data; new_no = 0; end
                    endcase
                end
                6: if (!arg[7]) begin // IRQ. Clear takes priority over Wait. Bit 3 ignored.
                    if (arg[6]) clear_irq[flag] = 1;
                    else begin
                        if (!retry) raise_irq[flag] = 1;
                        stall = arg[5] && (!retry || irq[flag]);
                        new_waiting = stall;
                    end
                end
                7: begin // SET
                    data = {27'b0,literal};
                    case (field)
                        0: write_level = 1;
                        1: new_x = data;
                        2: new_y = data;
                        4: write_dir = 1;
                    endcase
                end
            endcase
            if (stall) begin
                new_pc = pc; new_delay = delay;
                new_pending = pending; new_forced = forced;
            end
            if (write_level || write_dir) begin
                // Select a bit of the actual logical OUT result. A
                // transparent field removes both old writes on this edge.
                accept = op != 3 || !execctrl[18] || data[execctrl[23:19]];
                next_saved = {execctrl[17] && accept, write_dir, op == 7, data};
                level_mask = (accept && write_level) ? writes : 0;
                dir_mask = (accept && write_dir) ? writes : 0;
                levels = rotate(data,base);
                directions = rotate(data,base);
            end
            // Side-set applies even on a stall and wins on overlapping bits.
            if (!optional_side || timing[4]) begin
                if (execctrl[29]) begin
                    dir_mask = dir_mask | side_mask;
                    directions = (directions & ~side_mask) | (side_value & side_mask);
                end else begin
                    level_mask = level_mask | side_mask;
                    levels = (levels & ~side_mask) | (side_value & side_mask);
                end
            end
        end
        // 3.5.4.2. Refill after the shift, or on a non-OUT tick, including
        // a delay. An empty OUT still stalls for the refill tick.
        if (tick && autopull && new_no >= pull_at && !empty) begin
            pop = 1; new_osr = tx_word; new_no = 0;
        end
        if (direct) begin
            // A stalled immediate word owns the single pending slot.
            // An EXEC or an explicit PC write takes over. Otherwise,
            // resume the suspended program, even at a second IRQ phase.
            if (stall) begin
                new_latch = immediate; new_pending = 1; new_forced = 1;
                new_delay = 0;
            end else if (!forced && !new_pending &&
                         !(op == 0 && take) && !((op == 3 || op == 5) && field == 5)) begin
                new_latch = latch; new_pending = pending;
                new_waiting = waiting; new_delay = delay;
            end
        end
        if (inject) begin
            // INJECT-DELAY: replacing the slot discards any old delay,
            // including one requested by the current instruction.
            new_delay = 0;
            new_pending = 1; new_forced = 1; new_latch = injected;
            new_waiting = 0;
        end
        if (restart) begin
            next_saved = 0;
            new_ni = 0; new_no = 32; new_isr = 0; new_delay = 0;
            new_waiting = 0; new_pending = 0; new_forced = 0;
        end
    end
endmodule
