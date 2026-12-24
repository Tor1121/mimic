// SPDX-License-Identifier: Apache-2.0
// Bound inside mimic_sm with one additional, arbitrary 5-bit position.
// Reconstruct an issue without using evaluate, active, tick or the decoder.
wire [15:0] a_word = exec_valid ? exec_instr : mem_instr;
wire a_issue = forced || (en && div_cnt == 0 && delay == 0 &&
                         !(pio_options[2] && phase));
wire a_wait = a_issue && a_word[15:13] == 3'd1;
wire [1:0] a_kind = a_word[6:5];
wire a_v0 = pio_options[3];

// All four WAIT sources. The JMP_PIN offset consists of only two bits.
wire [4:0] a_in = cfg_pinctrl[19:15] + a_word[4:0];
wire [4:0] a_jmp = cfg_execctrl[28:24] + a_word[1:0];
wire [1:0] a_low = a_word[1:0] + (a_word[4] ? SM_ID : 2'd0);
wire [2:0] a_flag = {a_word[2], a_low};
wire a_high = a_kind == 0 ? pins[a_word[4:0]] :
              a_kind == 1 ? pins[a_in] :
              a_kind == 2 ? irq[a_flag] : pins[a_jmp];
wire a_mismatch = a_word[7] != a_high;
wire a_block = a_mismatch && !(a_kind == 3 && a_v0);
wire [7:0] a_clear = a_kind == 2 && a_word[7] && a_high ? 8'd1 << a_flag : 0;
wire a_wait_ok = !a_wait || (stall == a_block && wait_stall == a_block &&
                 irq_set == 0 && irq_clr == a_clear && !wp && !wd && !jump && !exec_new);

// Enumerate up to five destinations forwards, including wrap past bit 31.
// The optional enable occupies the highest slot, never a data destination.
wire [2:0] a_raw = cfg_pinctrl[31:29];
wire [2:0] a_n = a_raw >= 6 ? 3'd5 : a_raw;
wire a_opt = cfg_execctrl[30];
wire a_dir = cfg_execctrl[29];
wire a_gate = a_issue && a_n != 0 && (!a_opt || a_word[12]);
wire [9:0] a_aligned = {5'b0, a_word[12:8]} << a_n;
wire [4:0] a_hits;
genvar a_i;
generate for (a_i = 0; a_i < 5; a_i = a_i + 1) begin : a_destinations
    wire [4:0] destination = cfg_pinctrl[14:10] + a_i;
    assign a_hits[a_i] = a_gate && a_n > (a_i + a_opt) && audit_pin == destination;
end endgenerate
wire a_claim = |a_hits;
wire a_data = |(a_hits & a_aligned[9:5]);
wire a_level = a_claim && !a_dir;
wire a_enable = a_claim && a_dir;
wire a_decode_ok = (evaluate == a_issue && instr == a_word && ss_active == a_gate &&
                    ss_pins[audit_pin] == a_level && ss_dirs[audit_pin] == a_enable);

// Compare both final writer ports, independent of stall and Manchester phase.
// Ordinary main masks/data in this equation are the inputs to the priority mux.
wire a_priority_ok =
    pins_mask[audit_pin] == (a_level || ip_mask[audit_pin]) &&
    dirs_mask[audit_pin] == (a_enable || id_mask[audit_pin]) &&
    pins_val[audit_pin] == (a_level ? a_data : (ip_mask[audit_pin] && w_val32[audit_pin])) &&
    dirs_val[audit_pin] == (a_enable ? a_data : (id_mask[audit_pin] && w_val32[audit_pin]));

// The returning Manchester half also gets an independent two-bit reference.
// A first half or an ordinary write cancels it. A side bit supersedes it
// only on the level plane. No retained direction replays under this writer.
wire a_flip = cod_tx_flip && en && div_cnt == 0 && !(wp || wd || cod_rearm);
wire [4:0] a_second = cfg_pinctrl[4:0] + 5'd1;
wire a_first_bit = audit_pin == cfg_pinctrl[4:0];
wire a_second_bit = audit_pin == a_second;
wire a_lane = a_first_bit || a_second_bit;
wire a_return = (a_first_bit && !cod_tx_level) || (a_second_bit && cod_tx_level);
wire a_flip_ok = fl_go == a_flip && (!a_flip || (
    pins_mask[audit_pin] == (a_level || a_lane) && dirs_mask[audit_pin] == a_enable &&
    pins_val[audit_pin] == (a_level ? a_data : a_return) &&
    dirs_val[audit_pin] == (a_enable && a_data)));

(* keep *) wire a_ok = a_wait_ok && a_decode_ok && a_priority_ok && a_flip_ok;

// Activity witnesses only. These expressions constrain no universal query.
(* keep *) wire a_jmp_miss = a_wait && a_kind == 3 && a_mismatch && a_claim;
(* keep *) wire a_retry = a_wait && stall && a_claim && a_data &&
                          (a_dir ? dirs_val[audit_pin] : pins_val[audit_pin]);
(* keep *) wire a_overlap = a_retry && a_flip && a_lane && !a_return;
(* keep *) wire a_collision = a_wait && a_block && a_claim && a_data &&
                               a_flip && a_lane && !a_return;
(* keep *) wire a_silent = a_wait && a_opt && a_n != 0 && !a_word[12] && !a_claim;
(* keep *) wire a_wrapped = a_claim && a_raw == 7 && cfg_pinctrl[14:10] == 31 && audit_pin == 3;
(* keep *) wire a_phase = en && div_cnt == 0 && phase && !forced && pio_options[2] &&
                          !a_issue && !ss_active && a_word[12] && a_n != 0;
