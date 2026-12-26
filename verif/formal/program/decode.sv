// SPDX-License-Identifier: Apache-2.0
// A separate reference for the combinational decoder. No imports from
// the step checker, the model or the implementation. RP2040 ch. 3.4-3.5.
// Compare routing requests on issue, with both automatic transfers off,
// arbitrary full and empty signals, and no outstanding IRQ acknowledgement.
module decode(
    input [15:0] word,
    input [2:0] width,
    input optional, to_dirs,
    input [4:0] base, in_base, jump_pin,
    input [31:0] pins, x, y, isr, osr,
    input [4:0] status_control,
    input [7:0] flags,
    input [5:0] shifted_in, shifted_out,
    input [4:0] push_threshold, pull_threshold,
    input empty, full
);
    localparam [1:0] ID = `MACHINE;
    wire [31:0] pin_config = {width,3'd5,6'd32,in_base,base,10'b0};
    wire [31:0] exec_config = {1'b0,optional,to_dirs,jump_pin,19'b0,status_control};
    wire [31:0] shift_config = {2'b0,pull_threshold,push_threshold,20'b0};

    // Lay the six possible fields out explicitly, including the enable bit.
    reg [4:0] delay, side;
    always @* begin
        case (width)
            0: begin delay = word[12:8]; side = 0; end
            1: begin delay = word[11:8]; side = word[12]; end
            2: begin delay = word[10:8]; side = word[12:11]; end
            3: begin delay = word[9:8];  side = word[12:10]; end
            4: begin delay = word[8];    side = word[12:9]; end
            default: begin delay = 0;    side = word[12:8]; end
        endcase
    end
    wire active = width != 0 && (!optional || word[12]);
    reg [31:0] mask, side_bits;
    integer k;
    always @* begin
        mask = 0;
        side_bits = 0;
        for (k = 0; k < 5; k = k+1)
            if (active && k + optional < width) begin
                mask[(base+k)%32] = 1;
                side_bits[(base+k)%32] = side[k];
            end
    end

    // High and low byte patterns, independent of the instruction's timing.
    wire [15:0] code = word & 16'he0ff;
    wire jmp = code < 16'h2000;
    wire wait_op = code >= 16'h2000 && code < 16'h4000;
    wire shift_in = code >= 16'h4000 && code < 16'h6000;
    wire shift_out = code >= 16'h6000 && code < 16'h8000;
    wire push_op = (code & 16'he09f) == 16'h8000;
    wire pull_op = (code & 16'he09f) == 16'h8080;
    wire mov = code >= 16'ha000 && code < 16'hc000;
    wire irq_op = (code & 16'he080) == 16'hc000;
    wire set_op = code >= 16'he000;
    wire [2:0] selector = (code >> 5) & 7;
    wire [4:0] index = code % 32;
    wire [5:0] count = index == 0 ? 32 : index;
    wire [2:0] flag = (index & 4) | ((index + (index >= 16 ? ID : 0)) % 4);
    wire [4:0] pin = jmp ? jump_pin :
                     (selector % 4 == 1) ? (in_base + index) % 32 :
                     (selector % 4 == 3) ? (jump_pin + index % 4) % 32 : index;
    wire wait_irq = wait_op && selector % 4 == 2;
    wire wait_value = wait_irq ? flags[flag] : pins[pin];
    wire do_push = push_op && (!word[6] || shifted_in >= (push_threshold ? push_threshold : 32));
    wire do_pull = pull_op && (!word[6] || shifted_out >= (pull_threshold ? pull_threshold : 32));
    wire [7:0] raised = irq_op && !word[6] ? 8'b1 << flag : 0;
    wire [7:0] cleared = (irq_op && word[6]) || (wait_irq && word[7] && flags[flag])
                         ? 8'b1 << flag : 0;
    wire blocked = (wait_op && wait_value != word[7]) ||
                   (irq_op && !word[6] && word[5]) ||
                   (word[5] && ((do_push && full) || (do_pull && empty)));

    wire [3:0] tx = empty ? 0 : 1;
    wire [3:0] rx = full ? 4 : 0;
    reg [31:0] operand;
    reg branch;
    always @* begin
        case (mov ? word[2:0] : selector)
            0: operand = (pins >> in_base) | (pins << (32-in_base));
            1: operand = x;
            2: operand = y;
            5: operand = (status_control[4] ? rx : tx) < status_control[3:0] ? '1 : 0;
            6: operand = isr;
            7: operand = osr;
            default: operand = 0;
        endcase
        case (selector)
            0: branch = 1;
            1: branch = !x;
            2: branch = |x;
            3: branch = !y;
            4: branch = |y;
            5: branch = x != y;
            6: branch = pins[jump_pin];
            7: branch = shifted_out < (pull_threshold ? pull_threshold : 32);
        endcase
    end

    // Cut at the instruction input and issue strobe. No fetch, feedback
    // from EXEC, clocking, or state transition is involved in this query.
    wire [2:0] op, hi, src_sel, irqn;
    wire [4:0] idx, ds, pin_idx, delay_field, ss_field;
    wire [7:0] arg, irq_set, irq_clr;
    wire [5:0] n;
    wire [31:0] ss_pins, ss_dirs, ss_val32, mov_val, src_val;
    wire ss_active, wp, wd, load_x, load_y, exec_new, jump, push, pop_instr, stall;
    mimic_sm dut (
        .clk(1'b0), .rst_n(1'b1), .en(1'b0), .restart(1'b0), .clkdiv_restart(1'b0),
        .cfg_clkdiv(32'h10000), .cfg_wdt_limit(24'b0), .pad_oe(8'b0),
        .cod_nrzi(1'b0), .cod_stuff(3'b0), .cod_idle(1'b0), .cod_manch(1'b0),
        .cod_lvl(1'b0), .mrx_valid(1'b0), .mrx_bit(1'b0), .pages_en(1'b0),
        .crc_send(1'b0), .crc_send_bit(1'b0), .tx_data(32'b0), .mem_instr(word),
        .force_valid(1'b0), .force_instr(16'b0), .tx_level(tx), .rx_level(rx),
        .x(x), .y(y), .isr(isr), .osr(osr),
        .instr(word), .evaluate(1'b1), .phase(1'b0),
        .isr_cnt(shifted_in), .osr_cnt(shifted_out),
        .cfg_extctrl(32'b0), .cfg_pinctrl(pin_config),
        .cfg_execctrl(exec_config), .cfg_shiftctrl(shift_config),
        .rx_full(full), .tx_empty(empty), .irq(flags), .pins(pins), .pads_now(pins[15:0]),
        .op(op), .hi(hi), .idx(idx), .arg(arg), .ds(ds), .n(n),
        .src_sel(src_sel), .irqn(irqn), .pin_idx(pin_idx), .delay_field(delay_field),
        .ss_field(ss_field), .ss_active(ss_active), .ss_pins(ss_pins), .ss_dirs(ss_dirs),
        .ss_val32(ss_val32), .wp(wp), .wd(wd), .load_x(load_x), .load_y(load_y),
        .exec_new(exec_new), .jump(jump), .mov_val(mov_val), .src_val(src_val),
        .push(push), .pop_instr(pop_instr), .irq_set(irq_set), .irq_clr(irq_clr), .stall(stall)
    );

    // Check the first reference's field extraction against the same table.
    wire [2:0] ref_op, ref_field, ref_flag;
    wire [4:0] ref_literal, ref_timing, ref_delay;
    wire [7:0] ref_arg;
    wire [5:0] ref_n;
    wire [31:0] ref_mask, ref_side, ref_source;
    pio_step checker_step (
        .id(ID), .fetched(word), .pending(1'b0), .enabled(1'b1), .forced(1'b0),
        .delay(5'b0), .remaining(16'b0), .restart(1'b0), .inject(1'b0),
        .pinctrl(pin_config), .execctrl(exec_config), .shiftctrl(shift_config),
        .pins(pins), .irq(flags), .waiting(1'b0), .ni(shifted_in), .no(shifted_out),
        .tx_level(tx), .rx_level(rx), .tx_word(32'b0), .x(x), .y(y), .isr(isr), .osr(osr),
        .pc(5'b0), .restart_div(1'b0), .clkdiv(32'h10000), .fraction(8'b0),
        .other_sets(8'b0), .other_clears(8'b0), .injected(16'b0), .latch(16'b0),
        .source(ref_source),
        .op(ref_op), .arg(ref_arg), .field(ref_field), .literal(ref_literal),
        .timing(ref_timing), .n(ref_n), .flag(ref_flag), .side_mask(ref_mask),
        .side_value(ref_side), .new_delay(ref_delay)
    );

    wire schedules = (mov && selector == 4) || (shift_out && selector == 7);
    wire writes = set_op || shift_out || mov;
    always @* if (width <= 5) begin
        assert ({op,ds,arg} == word && {hi,idx} == word[7:0]);
        assert ({ref_op,ref_timing,ref_arg} == word && {ref_field,ref_literal} == word[7:0]);
        assert (delay_field == delay && ss_field == side && ss_active == active);
        assert (ss_pins == (to_dirs ? 0 : mask));
        assert (ss_dirs == (to_dirs ? mask : 0));
        assert ((ss_val32 & mask) == side_bits);
        assert ((active ? ref_mask : 0) == mask && (ref_side & mask) == side_bits);
        assert (ref_delay == (blocked || schedules ? 0 : delay));
        if (shift_in || shift_out) assert (n == count && ref_n == count);
        if (shift_in || mov) assert (src_sel == (mov ? word[2:0] : selector));
        if (shift_in || mov) assert (src_val == operand && ref_source == operand);
        if (irq_op || wait_irq) assert (irqn == flag && ref_flag == flag);
        if ((jmp && selector == 6) || (wait_op && !wait_irq)) assert (pin_idx == pin);
        assert (load_x == ((jmp && selector == 2) || (writes && selector == 1)));
        assert (load_y == ((jmp && selector == 4) || (writes && selector == 2)));
        assert (wp == (writes && selector == 0));
        assert (wd == ((mov && selector == 3) || ((shift_out || set_op) && selector == 4)));
        assert (exec_new == schedules);
        assert (jump == (jmp ? branch : (mov || shift_out) && selector == 5));
        assert (push == (do_push && !full) && pop_instr == (do_pull && !empty));
        assert (irq_set == raised && irq_clr == cleared && stall == blocked);
        if (mov) begin
            // Reserved operation 3 passes through, unlike the silicon sample.
            if (word[4:3] == 1) assert (mov_val == ~src_val);
            else if (word[4:3] != 2) assert (mov_val == src_val);
        end
    end
    genvar j;
    generate for (j=0; j<32; j=j+1) begin : reverse
        always @* if (mov && word[4:3] == 2) assert (mov_val[j] == src_val[31-j]);
    end endgenerate
endmodule
