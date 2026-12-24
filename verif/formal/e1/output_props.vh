// SPDX-License-Identifier: Apache-2.0
// Attached to a temporary copy of the complete machine by prove_outputs.py.
// Symbolic selector, data, count, both shifts and counter state. Reference
// the logical result, not the early-select hardware used in the chip.
wire p_out = instr[15:13] == 3'b011;
wire p_mov = instr[15:13] == 3'b101;
wire p_set = instr[15:13] == 3'b111;
wire p_direction = p_mov ? instr[7:5] == 3 : instr[7:5] == 4;
wire p_output = evaluate && !stall && (p_mov || p_out || p_set) && !(p_mov && p_direction && pio_options[3])
                && (instr[7:5] == 0 || p_direction);
wire p_allowed = !(p_out || (p_mov && instr[7:5] == 0 && pio_options[2])) || !cfg_execctrl[18] || res[cfg_execctrl[23:19]];

`ifdef CHECK_SELECT
always @* begin
    assert(allow_write == p_allowed);
    assert(p_output == ((wp || wd) && !stall));
    if (p_output) begin
        assert(w_setmap == p_set);
        assert(wd == p_direction);
        assert(!fl_go);
    end
    if (p_mov && instr[4:3] == 3)
        assert(mov_val == (pio_options[0] ? ~bitrev(src_val) : src_val));
end
`endif

`ifdef CHECK_HISTORY
// Every legal clock, including a stall, a divider gap, shutdown, restart
// and a direct force. No constraint on the instruction or programming bus.
reg p_seen;
initial p_seen = 0;
always @(posedge clk) begin
    p_seen <= 1;
    if (p_seen && rst_n) begin
        if (!$past(rst_n) || $past(restart || !cfg_execctrl[17] || fl_go))
            assert(!held_valid);
        else if ($past(p_output)) begin
            assert(held_valid == $past(p_allowed));
            if (held_valid) begin
                assert(held_dir == $past(p_direction));
                assert(held_data == $past(res));
                assert(held_set == $past(p_set));
            end
        end else begin
            assert(held_valid == $past(held_valid));
            if (held_valid)
                assert({held_data, held_set, held_dir} == $past({held_data, held_set, held_dir}));
        end
        if ($past(rst_n && forced && pio_options[1] && !stall))
            assert(delay == (($past(pio_options[2]) && !$past(restart)) ? $past(delay) : 0));
    end
end
`endif

`ifdef CHECK_MAPPING
// Use subtraction on the ring, independently of the rotators. Include
// disjoint level and direction writes from side-set on this very clock.
(* anyconst *) reg [4:0] p_pin;
wire p_saved = !p_output && cfg_execctrl[17] && held_valid;
wire p_set_region = p_output ? p_set : held_set;
wire [4:0] p_bit = p_pin - (p_set_region ? set_base : out_base);
wire [5:0] p_width = p_set_region ? {3'd0, set_count} : out_count;
wire p_dir = p_output ? p_direction : held_dir;
wire p_cover = (p_output ? p_allowed : p_saved) && ({1'b0, p_bit} < p_width);
wire p_value = p_output ? res[p_bit] : held_data[p_bit];
wire p_main = p_cover && !p_dir;
wire p_oe = p_cover && p_dir;
always @* if (!fl_go) begin
    assert(pins_mask[p_pin] == (ss_pins[p_pin] || p_main));
    assert(dirs_mask[p_pin] == (ss_dirs[p_pin] || p_oe));
    assert(pins_val[p_pin] == (ss_pins[p_pin] ? ss_val32[p_pin] : p_main && p_value));
    assert(dirs_val[p_pin] == (ss_dirs[p_pin] ? ss_val32[p_pin] : p_oe && p_value));
end
`endif
