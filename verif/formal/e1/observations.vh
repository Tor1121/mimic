// SPDX-License-Identifier: Apache-2.0
// Bind at the end of mimic_sm. p_pin is an extra, independent *input*.
// It is arbitrary on each edge. No constraint on instruction or history.
wire p_out = op == 3;
wire p_set = op == 7;
wire p_mov = op == 5;
wire p_dir = p_mov ? hi == 3 && !pio_options[3] : hi == 4;
wire p_write = evaluate && !stall && (p_out || p_set || p_mov) &&
               (hi == 0 || p_dir);
wire p_inline = cfg_execctrl[18] && (p_out || (p_mov && hi == 0 && pio_options[2]));
wire p_allowed = !p_inline || res[cfg_execctrl[23:19]];
// Evaluate arbitrary bit of MOV from the source, independently of mov_val.
wire p_inv = arg[3] && (pio_options[0] || !arg[4]);
wire p_rev = arg[4] && (pio_options[0] || !arg[3]);
wire [4:0] p_sel = cfg_execctrl[23:19];
wire p_enable = src_val[p_rev ? (31 - p_sel) : p_sel] ^ p_inv;

wire p_use_set = p_write ? p_set : held_set;
wire p_dirs = p_write ? p_dir : held_dir;
wire [4:0] p_bit = p_pin - (p_use_set ? set_base : out_base);
wire [5:0] p_width = p_use_set ? {3'd0,set_count} : out_count;
wire p_driven = (p_write ? p_allowed : cfg_execctrl[17] && held_valid) &&
                ({1'b0,p_bit} < p_width);
wire p_value = p_write ? res[p_bit] : held_data[p_bit];
wire p_dx = p_driven && p_dirs, p_tx = p_driven && !p_dirs;

// Do not reuse the implementation's side-set detector, mask or rotation.
wire [4:0] p_side_bit = p_pin - sideset_base;
wire p_side = evaluate && ss_count != 0 && (!side_en || ds[4]) &&
              p_side_bit < ss_count - side_en;
wire p_side_data = ds[5 - ss_count + p_side_bit];
wire p_dir_side = p_side && side_pindir;
wire p_pin_side = p_side && !side_pindir;

always @* begin
    assert(allow_write == p_allowed);
    assert(p_write == ((wp || wd) && !stall));
    if (p_mov)
        assert(res[p_sel] == p_enable);
    if (p_write) begin
        assert(w_setmap == p_set);
        assert(wd == p_dir);
        assert(!fl_go);
    end
    if (!fl_go) begin
        assert(pins_mask[p_pin] == (p_pin_side || p_tx));
        assert(dirs_mask[p_pin] == (p_dir_side || p_dx));
        assert(pins_val[p_pin] == (p_pin_side ? p_side_data : p_tx && p_value));
        assert(dirs_val[p_pin] == (p_dir_side ? p_side_data : p_dx && p_value));
    end
end

// Check the instruction transfer separately from an independent background
// refill. Include every combination of threshold, fullness and blocking.
wire p_pull = arg[7];
wire p_peek = cfg_extctrl[31] && arg == 8'ha1;
wire p_transfer = idx == 0 || p_peek || (!cfg_extctrl[31] && pio_options[2]);
wire p_need = p_transfer && (p_pull ?
    (!arg[6] || osr_cnt >= pull_thresh) && (p_peek || !autopull || osr_cnt != 0) :
    (!arg[6] || isr_cnt >= push_thresh));
wire p_blocked = p_need && (p_pull ? tx_empty : rx_full);
always @* if (evaluate && op == 4) begin
    assert(stall == (arg[5] && p_blocked));
    assert(pop_instr == (p_need && p_pull && !tx_empty && !p_peek));
    assert(rx_push == (p_need && !p_pull && !rx_full));
    assert(txstall == (p_pull && p_blocked));
    assert(rxstall == (!p_pull && p_blocked));
    if (p_pull && p_need && !stall) begin
        assert(osr_written && osr_cnt_e == 0);
        assert(osr_e == (tx_empty ? x : tx_data));
        assert(!refill);
    end else begin
        assert(!osr_written && osr_cnt_e == osr_cnt && osr_e == osr);
    end
    if (!p_pull && p_need && !stall) begin
        assert(isr_n == 0 && isr_cnt_n == 0);
        if (!rx_full) assert(rx_data == isr);
    end else begin
        assert(isr_n == isr && isr_cnt_n == isr_cnt);
    end
end

// Delayed assertions use one arbitrary prior transition. No assumption of
// PC zero, divider one, empty queues, or absence of concurrent host writes.
reg p_seen;
initial p_seen = 0;
wire p_wait = evaluate && op == 6 && hi == 1;
wire [2:0] p_target = {idx[2], idx[1:0] + (idx[4] ? SM_ID : 2'd0)};
always @* begin
    if (pio_options[2]) begin
        assert(cur_instr == mem_instr);
        assert(exec_stalled == (forced || child_blocked));
        if (p_wait)
            assert(!stall && irq_set == (8'd1 << p_target));
        if (active && !forced && phase)
            assert(!evaluate && !do_delay && !ss_active && !txstall && !rxstall);
        if (forced) assert(evaluate);
    end
end
always @(posedge clk) begin
    p_seen <= 1;
    if (p_seen && rst_n && $past(rst_n)) begin
        if ($past(restart || !cfg_execctrl[17] || fl_go))
            assert(!held_valid);
        else if ($past(p_write)) begin
            assert(held_valid == $past(p_allowed));
            if (held_valid)
                assert({held_dir,held_set,held_data} == $past({p_dir,p_set,res}));
        end else
            assert({held_valid,held_dir,held_set,held_data} ==
                   $past({held_valid,held_dir,held_set,held_data}));
        if ($past(force_valid || restart)) assert(!child_blocked);
        else if ($past(evaluate))
            assert(child_blocked == $past(exec_valid && stall && !wdt_fire));
        else assert(child_blocked == $past(child_blocked));
        if ($past(pio_options[2] && !restart)) begin
            if ($past(force_valid))
                assert(forced && exec_valid && exec_instr == $past(force_instr));
            else if ($past(evaluate && !stall && exec_new)) begin
                assert(exec_valid && forced == $past(forced));
                assert(exec_instr == $past(res[15:0]));
            end
            if ($past(forced)) assert(delay == $past(delay));
            if ($past(p_wait)) begin
                assert(phase && wait_index == $past(p_target));
                if (!$past(exec_valid))
                    assert(pc == $past(pc == wrap_top ? wrap_bottom : pc + 5'd1));
                if (!$past(force_valid)) assert(!forced && !exec_valid);
            end else if ($past(forced && !wdt_fire))
                assert({phase,wait_index} == $past({phase,wait_index}));
            if ($past(active && phase && !forced && !wdt_fire)) begin
                assert(pc == $past(pc) && delay == $past(delay));
                assert(phase == $past(irq[wait_index]));
            end
        end
    end
end
