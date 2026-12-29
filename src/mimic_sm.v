// SPDX-License-Identifier: Apache-2.0
//
// mimic_sm: one programmable-I/O state machine.
//
// Executes one PIO-compatible instruction per enabled clock tick. Everything
// the machine does in a cycle is computed combinationally from the state at
// the start of that cycle (the big always @* block below), then committed at
// the clock edge. The structure follows sw/mimic/model.py (_eval/_execute)
// line for line; the two are compared register by register after every clock
// in verif/lockstep.

`default_nettype none

module mimic_sm #(
    parameter [1:0] SM_ID = 2'd0,
    parameter MRX = 0, parameter SUPPORT_COMPAT = 0
) (
    input  wire        clk,
    input  wire        rst_n,

    // control from the register block (single-cycle strobes)
    input  wire        en,
    input  wire        restart,
    input  wire        clkdiv_restart,
    input  wire [7:0]  pad_oe,         // which bidirectional pads the chip is driving (EDGESYNC, coder)

    // line coder settings (CODER_CTRL), shared by the machines
    input  wire        cod_nrzi,       // a 0 is a change of level, a 1 is none
    input  wire [2:0]  cod_stuff,      // a stuff bit after this many ones; 0: none
    input  wire        cod_idle,       // level of the first line when idle
    input  wire        cod_manch,      // Manchester: the pair is inverted one tick after a coded OUT
    input  wire        cod_lvl,        // stuffing counts equal levels of either kind (CAN)
    input  wire        mrx_valid,      // the Manchester receiver (mimic_mrx) has a bit ...
    input  wire        mrx_bit,        // ... and this is it
    output wire        mrx_take,       // a coded IN of this machine takes it
    input  wire        force_valid,
    input  wire [15:0] force_instr,
    input  wire [3:0]  pio_options,     // {V0, MEASURED, IGNORE_DELAY, MOV}
    // configuration registers (RP2040 layouts; EXTCTRL is Mimic-specific)
    input  wire [31:0] cfg_clkdiv,
    input  wire [31:0] cfg_execctrl,
    input  wire [31:0] cfg_shiftctrl,
    input  wire [31:0] cfg_pinctrl,
    input  wire [31:0] cfg_extctrl,
    input  wire [23:0] cfg_wdt_limit,

    // instruction memory (address is relative to this machine's window)
    output wire [4:0]  pc_o,
    input  wire [15:0] mem_instr,

    // environment
    input  wire [31:0] pins,
    input  wire [15:0] pads_now,       // the pads without INPUT_STAGE's extra clock
    input  wire [7:0]  irq,

    // FIFOs
    input  wire        tx_empty,
    input  wire [31:0] tx_data,
    input  wire [3:0]  tx_level,
    output wire        tx_pop,
    input  wire        rx_full,
    input  wire [3:0]  rx_level,
    output wire        rx_push,
    output wire [31:0] rx_data,

    // effects on shared state
    output wire [31:0] pins_val,
    output wire [31:0] pins_mask,
    output wire [31:0] dirs_val,
    output wire [31:0] dirs_mask,

    // CRC unit (mimic_crc), for a machine with EXTCTRL.CRC set
    input  wire        crc_send,       // the unit is enabled and in send mode
    input  wire        crc_send_bit,   // the bit it would send
    output wire        crc_step,       // a one-bit IN or OUT of data was executed ...
    output wire        crc_step_bit,   // ... and this is the bit
    output wire        crc_sent,       // a one-bit OUT took the unit's bit instead
    output wire [2:0]  crc_pins_val,   // its write to the unit's control pins 24..26
    output wire [2:0]  crc_pins_mask,
    // the store (mimic_store), for a machine whose page pins are switched on
    input  wire        pages_en,
    output wire [4:0]  page_val,       // its write to the page pins 27..31
    output wire [4:0]  page_mask,
    output reg  [7:0]  irq_set,
    output reg  [7:0]  irq_clr,
    output wire        txstall,
    output wire        rxstall,
    output wire        wdt_fire,

    // visibility for the host debug registers
    output wire [15:0] cur_instr,
    output wire        exec_stalled,
    output wire [31:0] dbg_x,
    output wire [31:0] dbg_y,
    output wire [31:0] dbg_isr,
    output wire [31:0] dbg_osr,
    output wire [31:0] dbg_state
);

    // ---------------------------------------------------------------- state
    reg [4:0]  pc;
    reg [31:0] x, y, isr, osr;
    reg [5:0]  isr_cnt, osr_cnt;     // 0..32
    reg [4:0]  delay;
    reg        exec_valid; reg [15:0] exec_instr;
    reg        forced;               // exec_instr was written by the host
    reg        phase;                // IRQ raised, waiting for a clear
    reg [2:0]  wait_index;           // resolved before PC advances
    reg        child_blocked;        // the child actually tried to issue
    reg [23:0] wdt_cnt;
    reg [15:0] div_cnt; reg [7:0] div_frac; reg div_late;

    // -------------------------------------------------------- configuration
    wire [3:0] status_n     = cfg_execctrl[3:0];
    wire       status_sel   = cfg_execctrl[4];
    wire [4:0] wrap_bottom  = cfg_execctrl[11:7];
    wire [4:0] wrap_top     = cfg_execctrl[16:12];
    wire [4:0] jmp_pin      = cfg_execctrl[28:24];
    wire       side_pindir  = cfg_execctrl[29];
    wire       side_en      = cfg_execctrl[30];

    wire       crc_attach   = cfg_extctrl[12];           // EXTCTRL.CRC
    wire       edgesync     = cfg_extctrl[13];           // EXTCTRL.EDGESYNC
    wire       coder        = cfg_extctrl[14];           // EXTCTRL.CODER
    wire       autopush     = cfg_shiftctrl[16];
    wire       autopull     = cfg_shiftctrl[17];
    wire       in_shiftdir  = cfg_shiftctrl[18];
    wire       out_shiftdir = cfg_shiftctrl[19];
    wire [5:0] push_thresh  = (cfg_shiftctrl[24:20] == 5'd0) ? 6'd32 : {1'b0, cfg_shiftctrl[24:20]};
    wire [5:0] pull_thresh  = (cfg_shiftctrl[29:25] == 5'd0) ? 6'd32 : {1'b0, cfg_shiftctrl[29:25]};

    wire [4:0] out_base     = cfg_pinctrl[4:0];
    wire [4:0] set_base     = cfg_pinctrl[9:5];
    wire [4:0] sideset_base = cfg_pinctrl[14:10];
    wire [4:0] in_base      = cfg_pinctrl[19:15];
    wire [5:0] out_count    = (cfg_pinctrl[25:20] > 6'd32) ? 6'd32 : cfg_pinctrl[25:20];
    wire [2:0] set_count    = (cfg_pinctrl[28:26] > 3'd5) ? 3'd5 : cfg_pinctrl[28:26];
    wire [2:0] ss_count     = (cfg_pinctrl[31:29] > 3'd5) ? 3'd5 : cfg_pinctrl[31:29];

    wire       wdt_en       = cfg_extctrl[16];
    wire [4:0] wdt_vec      = cfg_extctrl[21:17];
    wire [4:0] wdt_log2     = (cfg_extctrl[28:24] > 5'd23) ? 5'd23 : cfg_extctrl[28:24];

    wire [15:0] div_int     = cfg_clkdiv[31:16];
    wire [7:0]  div_fracval = cfg_clkdiv[15:8];

    // ------------------------------------------------------------- helpers
    // Rotations are written out as five stages of 2:1 selection, a barrel
    // rotator. The obvious (v << n) | (v >> (32 - n)) costs two shifters.
    function [31:0] rotl32(input [31:0] v, input [4:0] a);
        reg [31:0] t;
        begin
            t = a[0] ? {v[30:0], v[31]}    : v;
            t = a[1] ? {t[29:0], t[31:30]} : t;
            t = a[2] ? {t[27:0], t[31:28]} : t;
            t = a[3] ? {t[23:0], t[31:24]} : t;
            t = a[4] ? {t[15:0], t[31:16]} : t;
            rotl32 = t;
        end
    endfunction

    // Only the low 16 outputs reach pads. Take the two largest steps
    // first so that later stages need fewer outputs once
    // the core is flattened. All 32 inputs can still reach pin 0.
    function [31:0] rotate_to_pads(input [31:0] v, input [4:0] a);
        reg [31:0] t;
        begin
            t = v;
            t = a[3] ? {t[23:0], t[31:24]}  : t;
            t = a[4] ? {t[15:0], t[31:16]}  : t;
            t = a[2] ? {t[27:0], t[31:28]}  : t;
            t = a[1] ? {t[29:0], t[31:30]}  : t;
            t = a[0] ? {t[30:0], t[31]}     : t;
            rotate_to_pads = t;
        end
    endfunction

    function [31:0] rotr32(input [31:0] v, input [4:0] a);
        reg [31:0] t;
        begin
            t = a[0] ? {v[0], v[31:1]}     : v;
            t = a[1] ? {t[1:0], t[31:2]}   : t;
            t = a[2] ? {t[3:0], t[31:4]}   : t;
            t = a[3] ? {t[7:0], t[31:8]}   : t;
            t = a[4] ? {t[15:0], t[31:16]} : t;
            rotr32 = t;
        end
    endfunction

    function [31:0] ones(input [5:0] n);       // n low bits set, n = 0..32
        reg [5:0] k;
        begin
            for (k = 6'd0; k < 6'd32; k = k + 6'd1)
                ones[k[4:0]] = (n > k);
        end
    endfunction

    // a run of `count` ones starting at bit `base`, wrapping past bit 31
    function [31:0] run32(input [4:0] base, input [5:0] count);
        reg [6:0] e;
        begin
            e = {2'd0, base} + {1'b0, count};                   // 0..63
            run32 = (ones(e[5] ? 6'd32 : e[5:0]) & ~ones({1'b0, base}))
                    | ones(e[5] ? {1'b0, e[4:0]} : 6'd0);
        end
    endfunction

    function [31:0] bitrev(input [31:0] v);
        integer k;
        begin
            for (k = 0; k < 32; k = k + 1)
                bitrev[k] = v[31 - k];
        end
    endfunction

    function [5:0] sat32(input [6:0] v);
        sat32 = (v > 7'd32) ? 6'd32 : v[5:0];
    endfunction

    // ------------------------------------------------- what runs this cycle
    wire tick     = (div_cnt == 16'd0);
    wire active   = forced | (en & tick);
    wire measured = (SUPPORT_COMPAT != 0) && pio_options[2];
    wire v0       = (SUPPORT_COMPAT != 0) && pio_options[3];
    wire poll_irq = active & ~forced & measured & phase;
    wire do_delay = active & ~forced & ~poll_irq & (delay != 5'd0);
    wire evaluate = active & ~do_delay & ~poll_irq;

    wire [15:0] instr = exec_valid ? exec_instr : mem_instr;
    wire [2:0]  op  = instr[15:13];
    wire [4:0]  ds  = instr[12:8];
    wire [7:0]  arg = instr[7:0];
    wire [4:0]  idx = arg[4:0];
    wire [2:0]  hi  = arg[7:5];
    wire        peek = cfg_extctrl[31] && arg == 8'hA1;  // PULL PEEK, even after autofill

    localparam [2:0] OP_JMP = 3'd0, OP_WAIT = 3'd1, OP_IN = 3'd2, OP_OUT = 3'd3,
                     OP_PUSHPULL = 3'd4, OP_MOV = 3'd5, OP_IRQ = 3'd6, OP_SET = 3'd7;

    // ----------------------------------------------------------- datapath
    wire [5:0]  n       = (idx == 5'd0) ? 6'd32 : {1'b0, idx};   // bit count
    wire [31:0] mask_n  = ones(n);
    wire [31:0] in_pins = rotr32(pins, in_base);
    wire [3:0]  level   = status_sel ? rx_level : tx_level;
    // EXTCTRL.STATIRQ: also all-ones while IRQ flag 4 + STATIRQ_SEL is up, so
    // that another machine (or the host) can make this one's "not ready" test
    // come out "not ready".
    wire        stat_held = cfg_extctrl[15] & irq[{1'b1, cfg_extctrl[23:22]}];
    wire [31:0] status  = ((level < status_n) | stat_held) ? 32'hFFFF_FFFF : 32'd0;

    // IN and MOV share one source multiplexer
    wire [2:0]  src_sel = (op == OP_MOV) ? arg[2:0] : hi;
    reg  [31:0] src_val;
    always @* begin
        case (src_sel)
            3'd0:    src_val = in_pins;
            3'd1:    src_val = x;
            3'd2:    src_val = y;
            3'd5:    src_val = status;
            3'd6:    src_val = isr;
            3'd7:    src_val = osr;
            default: src_val = 32'd0;       // NULL and reserved
        endcase
    end
    wire combine_mov = (SUPPORT_COMPAT != 0) & pio_options[0];
    wire [31:0] mov_val = (arg[4] && (!arg[3] || combine_mov) ? bitrev(src_val) : src_val)
                          ^ {32{arg[3] && (!arg[4] || combine_mov)}};
    wire ignore_forced_delay = (SUPPORT_COMPAT != 0) & pio_options[1];
    // One rotator serves IN and OUT, in both directions. A shift left by n
    // is a rotation left by n with the bottom n bits replaced; a shift right
    // is a rotation right by n (left by 32 - n) with the top n bits replaced.
    //   IN  left:  rotate the ISR, then put the data in the bottom n bits
    //   IN  right: put the data in the bottom n bits of the ISR, then rotate:
    //              they arrive at the top
    //   OUT left:  rotate the OSR: the n bits leaving are now at the bottom
    //   OUT right: the n bits leaving are at the bottom already; rotate and
    //              clear the top n
    wire        is_in    = (op == OP_IN);
    wire        sh_right = is_in ? in_shiftdir : out_shiftdir;

    // Line coder, receiving. An attached machine's one-bit IN PINS shifts in
    // the decoded bit: with NRZI, whether the first IN pin is as it was at
    // the last such IN. After `cod_stuff` ones the next bit is a stuff bit;
    // it, and any bit taken while both IN pins are low (the end of a packet
    // on a pair), is dropped: nothing is shifted, counted or given to the CRC
    // unit. While both IN pins are low the level and the run start afresh.
    // With LEVELS two low IN pins mean nothing; the level and the run start
    // afresh while the machine is stalled in a WAIT.
    // With MANCH, on the one machine that has the connection (MRX; machine 0
    // in the chip), the bit is the Manchester receiver's (mimic_mrx),
    // whatever the pins are. If the receiver has none the machine waits, and
    // that wait counts for the stall watchdog like a WAIT: the watchdog is
    // how a program finds the end of a frame.
    reg         cod_rx_level, cod_tx_level, cod_tx_flip;
    reg  [2:0]  cod_rx_run, cod_tx_run;
    wire        one_bit  = (idx == 5'd1);
    wire        stuff_on = coder & (cod_stuff != 3'd0);
    wire        rx_due   = stuff_on & (cod_rx_run >= cod_stuff);
    wire        tx_due   = stuff_on & (cod_tx_run >= cod_stuff);
    wire        cod_in   = coder & is_in & one_bit & (hi == 3'd0);
    wire        rx_end   = ~in_pins[0] & ~in_pins[1] & ~cod_lvl;
    wire        rx_same  = ~(in_pins[0] ^ cod_rx_level);
    wire        cod_mrx  = cod_manch & (MRX != 0);
    wire        rx_bit   = cod_mrx ? mrx_bit : cod_nrzi ? rx_same : in_pins[0];
    wire        mrx_wait = cod_in & cod_mrx & ~mrx_valid;
    // LEVELS: the run is of equal levels, whichever they are; what is
    // shifted in is still the level
    wire        rx_cnt   = (cod_nrzi | cod_lvl) ? rx_same : in_pins[0];
    wire        rx_drop  = cod_in & (rx_due | (rx_end & ~cod_mrx));
    wire [31:0] in_val   = cod_in ? {src_val[31:1], rx_bit} : src_val;

    wire [31:0] in_merge = (isr & ~mask_n) | (in_val & mask_n);
    wire [31:0] sh_in    = !is_in ? osr : in_shiftdir ? in_merge : isr;
    wire [4:0]  sh_amt   = sh_right ? (5'd0 - idx) : idx;
    wire [31:0] sh_out   = rotl32(sh_in, sh_amt);

    wire [31:0] isr_shifted = in_shiftdir ? sh_out
                                          : ((sh_out & ~mask_n) | (in_val & mask_n));
    wire [5:0]  isr_cnt_inc = sat32({1'b0, isr_cnt} + {1'b0, n});
    // an IN that would complete a word for which the RX FIFO has no room
    wire        in_held = ~rx_drop & autopush & (isr_cnt_inc >= push_thresh) & rx_full;

    wire [31:0] out_data    = (out_shiftdir ? osr : sh_out) & mask_n;

    // CRC unit: an attached machine's one-bit shifts are the unit's data, and
    // in send mode its one-bit OUT takes the unit's bit and leaves the OSR,
    // its count and the TX FIFO alone
    wire        crc_one  = crc_attach & (idx == 5'd1);
    wire        out_crc  = crc_one & crc_send;
    wire [31:0] out_mask    = out_shiftdir ? mask_n : bitrev(mask_n);
    wire [31:0] osr_shifted = sh_out & ~bitrev(out_mask);

    // Line coder, sending. An attached machine's one-bit OUT PINS writes two
    // pins, the level and its opposite; with NRZI the level changes for a 0.
    // After `cod_stuff` ones the next such OUT sends a stuff bit (a 0) and
    // leaves the OSR, its count, the TX FIFO and the CRC unit alone. While
    // the chip is not driving the first OUT pin the level and the run start
    // afresh. And while a stuff bit is due on either side, JMP X-- and
    // JMP Y-- jump without counting: in a loop of a one-bit shift and a
    // counting jump the stuff bit takes one turn that is not counted.
    wire        cod_out  = coder & (op == OP_OUT) & one_bit & (hi == 3'd0);
    wire        tx_stuff = cod_out & tx_due;
    // LEVELS: what is coded and counted is "the same level as the bit
    // before", so the level sent is the data itself and a stuff bit is the
    // opposite of the last level
    // Only a one-bit OUT uses the line coder. Take that bit directly
    // at the departing end of OSR.
    wire        tx_src   = out_crc ? crc_send_bit : out_shiftdir ? osr[0] : osr[31];
    wire        tx_bit   = ~tx_stuff & (cod_lvl ? ~(tx_src ^ cod_tx_level) : tx_src);
    // Manchester: the first half of a 1 is low (IEEE 802.3), and the second
    // half follows by itself at the machine's next tick (flip_due), through the
    // instruction's own pin-write path (fl_go, below): so not in a tick whose
    // instruction writes pins or directions itself, where it is dropped. A
    // rotator of its own for this cost a hundred times the routing overflow.
    wire        tx_lvl   = cod_manch ? ~tx_bit : (cod_nrzi | cod_lvl) ? cod_tx_level ^ ~tx_bit : tx_bit;
    wire        flip_due = cod_tx_flip & en & tick;
    wire        jmp_hold = rx_due | tx_due;
    wire        out0_off = (out_base[4:3] == 2'b00) & ~pad_oe[out_base[2:0]];
    wire [5:0]  osr_cnt_inc = sat32({1'b0, osr_cnt} + {1'b0, n});

    // IRQ index: 'rel' adds the machine number to the two LSBs, modulo 4
    wire [1:0] irq_rel = idx[1:0] + SM_ID;
    wire [2:0] irqn    = idx[4] ? {idx[2], irq_rel} : idx[2:0];

    // JMP PIN and the three pin forms of WAIT look at one pin: one selector
    wire [4:0] wait_pin_idx    = idx + in_base;
    wire [4:0] wait_jmppin_idx = jmp_pin + {3'd0, idx[1:0]};
    wire [4:0] pin_idx = (op == OP_JMP)      ? jmp_pin :
                         (arg[6:5] == 2'd0)  ? idx :
                         (arg[6:5] == 2'd1)  ? wait_pin_idx : wait_jmppin_idx;
    // An RP2040 reads the pins of IN_BASE one clock later than a pin that an
    // instruction names itself (verif/silicon/pio_input_age.py).
    wire        by_in_base = op != OP_JMP && arg[6:5] == 2'd1;
    wire [31:0] one_pin = {pins[31:16], (SUPPORT_COMPAT != 0 && !by_in_base) ? pads_now : pins[15:0]};
    wire       pin_bit = one_pin[pin_idx];

    // JMP tests and decrements X or Y, never both: one zero test and one
    // decrementer, on whichever the condition names
    wire        scr_y   = hi[2] | (hi[1] & hi[0]);          // conditions 3 and 4 are about Y
    wire [31:0] scr     = scr_y ? y : x;
    wire        scr_nz  = |scr;
    wire [31:0] scr_dec = scr - 32'd1;

    // Ordinary OUT delivers a field of the OSR. The other cases have
    // one value in common for the registers and the pins.
    wire        raw_out = (op == OP_OUT) & ~cod_out & ~out_crc;
    wire [31:0] other = (op == OP_OUT) ? (cod_out ? {30'd0, ~tx_lvl, tx_lvl} :
                                                    {31'd0, crc_send_bit}) :
                        (op == OP_MOV) ? mov_val : {27'd0, idx};
    wire [31:0] res = raw_out ? out_data : other;
    wire allow_write;
    // ------------------------------------------------ instruction execution
    reg        load_x, load_y;
    reg [31:0] isr_n, osr_e;
    reg [5:0]  isr_cnt_n, osr_cnt_e;
    reg        osr_written, stall, phase_n, wait_stall;
    reg        jump, exec_new, take, lvl;
    reg [4:0]  jump_addr;
    reg        wp, wd, w_setmap;          // pin write: levels / directions / SET mapping
    reg        cod_rearm;
    wire       fl_go = flip_due & ~cod_rearm & ~(wp | wd);
    wire [15:0] exec_new_instr = res[15:0];
    reg        push, pop_instr; reg [31:0] push_data;
    reg        txstall_r, rxstall_r;
    reg        crc_step_r, crc_sent_r;
    reg        cod_rx_level_n, cod_tx_level_n, cod_tx_flip_n;
    reg [2:0]  cod_rx_run_n, cod_tx_run_n;

    always @* begin
        load_x = 1'b0;  load_y = 1'b0;  isr_n = isr;  isr_cnt_n = isr_cnt;
        osr_e = osr;  osr_cnt_e = osr_cnt;  osr_written = 1'b0;
        stall = 1'b0;  phase_n = measured & forced & phase;  wait_stall = 1'b0;
        jump = 1'b0;  jump_addr = 5'd0;  take = 1'b0;  lvl = 1'b0;
        exec_new = 1'b0;
        wp = 1'b0;  wd = 1'b0;  w_setmap = 1'b0;
        push = 1'b0;  push_data = isr;  pop_instr = 1'b0;
        irq_set = 8'd0;  irq_clr = 8'd0;
        txstall_r = 1'b0;  rxstall_r = 1'b0;
        crc_step_r = 1'b0;  crc_sent_r = 1'b0;
        cod_rx_level_n = cod_rx_level;  cod_rx_run_n = cod_rx_run;
        cod_tx_level_n = cod_tx_level;  cod_tx_run_n = cod_tx_run;
        cod_tx_flip_n = cod_tx_flip;  cod_rearm = 1'b0;
        if (poll_irq) begin
            stall = 1'b1;  phase_n = irq[wait_index];  wait_stall = phase_n;
        end else if (evaluate) begin
            case (op)
            OP_JMP: begin
                case (hi)
                    3'd0: take = 1'b1;
                    3'd1: take = ~scr_nz;
                    3'd2: begin take = scr_nz | jmp_hold; if (!jmp_hold) load_x = 1'b1; end
                    3'd3: take = ~scr_nz;
                    3'd4: begin take = scr_nz | jmp_hold; if (!jmp_hold) load_y = 1'b1; end
                    3'd5: take = (x != y);
                    3'd6: take = pin_bit;
                    3'd7: take = (osr_cnt < pull_thresh);
                endcase
                jump = take;
                jump_addr = idx;
            end

            OP_WAIT: begin
                case (arg[6:5])
                    2'd2:    lvl = irq[irqn];
                    default: lvl = pin_bit;
                endcase
                stall = (lvl != arg[7]) && !(v0 && arg[6:5] == 2'd3);
                wait_stall = stall;
                // WAIT 1 IRQ clears the flag when it sees it
                if (arg[6:5] == 2'd2 && lvl && arg[7])
                    irq_clr[irqn] = 1'b1;
            end

            OP_IN: begin
                if (mrx_wait) begin
                    stall = 1'b1;  wait_stall = 1'b1;
                end else if (in_held) begin
                    // No room for the word this IN completes. It takes
                    // nothing and runs again on the next tick, so the word
                    // pushed in the end holds the source as it is then: what
                    // an RP2040 does (verif/silicon/pio_in_stall.py).
                    stall = 1'b1;  rxstall_r = 1'b1;
                end else begin
                    if (cod_in) begin
                        cod_rx_level_n = in_pins[0];
                        cod_rx_run_n = (rx_cnt & ~rx_drop) ? ((cod_rx_run == 3'd7) ? 3'd7 : cod_rx_run + 3'd1) : 3'd0;
                    end
                    if (!rx_drop) begin
                        crc_step_r = crc_one;
                        isr_n = isr_shifted;
                        isr_cnt_n = isr_cnt_inc;
                        if (autopush && isr_cnt_inc >= push_thresh) begin
                            push = 1'b1;  push_data = isr_shifted;
                            isr_n = 32'd0;  isr_cnt_n = 6'd0;
                        end
                    end
                end
            end

            OP_OUT: begin
                if (autopull && osr_cnt >= pull_thresh && !out_crc && !tx_stuff) begin
                    stall = 1'b1;
                    txstall_r = tx_empty;
                end else begin
                    if (cod_out) begin
                        cod_tx_level_n = tx_lvl;
                        cod_tx_flip_n = cod_manch & allow_write;
                        cod_rearm = cod_manch;      // this bit's first half: no second half in this tick
                        cod_tx_run_n = tx_bit ? ((cod_tx_run == 3'd7) ? 3'd7 : cod_tx_run + 3'd1) : 3'd0;
                    end
                    if (tx_stuff) begin
                        // the stuff bit: nothing else happens
                    end else if (out_crc) begin
                        crc_sent_r = 1'b1;
                    end else begin
                        crc_step_r = crc_one;
                        osr_e = osr_shifted;
                        osr_cnt_e = osr_cnt_inc;
                    end
                    case (hi)
                        3'd0: wp = 1'b1;
                        3'd1: load_x = 1'b1;
                        3'd2: load_y = 1'b1;
                        3'd3: ;
                        3'd4: wd = 1'b1;
                        3'd5: begin jump = 1'b1; jump_addr = res[4:0]; end
                        3'd6: begin isr_n = res; isr_cnt_n = n; end
                        3'd7: exec_new = 1'b1;
                    endcase
                end
            end

            OP_PUSHPULL: begin
                if (idx != 5'd0 && !peek && (!measured || cfg_extctrl[31])) begin
                    // With TX_PEEK enabled, only A1 adds a transfer.
                end else if (arg[7]) begin                       // PULL
                    if ((arg[6] && osr_cnt < pull_thresh) || (autopull && osr_cnt == 6'd0 && !peek)) begin
                        // ifempty and not empty, or autopull and the OSR is untouched
                        // (the barrier of the RP2040 datasheet): nothing to do
                    end else if (tx_empty) begin
                        txstall_r = 1'b1;
                        if (arg[5]) begin
                            stall = 1'b1;
                        end else begin
                            osr_e = x;  osr_cnt_e = 6'd0;  osr_written = 1'b1;
                        end
                    end else begin
                        osr_e = tx_data;  osr_cnt_e = 6'd0;  osr_written = 1'b1;
                        pop_instr = !peek;
                    end
                end else begin                                   // PUSH
                    if (arg[6] && isr_cnt < push_thresh) begin
                        // nothing to do
                    end else if (rx_full) begin
                        rxstall_r = 1'b1;
                        if (arg[5]) begin
                            stall = 1'b1;
                        end else begin
                            isr_n = 32'd0;  isr_cnt_n = 6'd0;
                        end
                    end else begin
                        push = 1'b1;  push_data = isr;
                        isr_n = 32'd0;  isr_cnt_n = 6'd0;
                    end
                end
            end

            OP_MOV: begin
                case (hi)
                    3'd0: wp = 1'b1;
                    3'd1: load_x = 1'b1;
                    3'd2: load_y = 1'b1;
                    3'd3: wd = !v0;
                    3'd4: exec_new = 1'b1;
                    3'd5: begin jump = 1'b1; jump_addr = res[4:0]; end
                    3'd6: begin isr_n = res; isr_cnt_n = 6'd0; end
                    3'd7: begin osr_e = res; osr_cnt_e = 6'd0; osr_written = 1'b1; end
                endcase
            end

            OP_IRQ: begin
                if (arg[7]) begin
                    // reserved encoding: no-op
                end else if (arg[6]) begin
                    irq_clr[irqn] = 1'b1;
                end else if (phase && !measured) begin
                    // flag was raised on the first cycle; wait until it is cleared
                    if (irq[irqn]) begin
                        stall = 1'b1;  phase_n = 1'b1;  wait_stall = 1'b1;
                    end
                end else begin
                    irq_set[irqn] = 1'b1;
                    if (arg[5]) begin
                        stall = !measured;  phase_n = 1'b1;  wait_stall = !measured;
                    end
                end
            end

            OP_SET: begin
                w_setmap = 1'b1;
                case (hi)
                    3'd0: wp = 1'b1;
                    3'd1: load_x = 1'b1;
                    3'd2: load_y = 1'b1;
                    3'd4: wd = 1'b1;
                    default: ;
                endcase
            end
            endcase
        end
    end
    reg [31:0] held_data; reg held_valid, held_dir, held_set;
    assign crc_step     = crc_step_r;
    assign crc_step_bit = is_in ? in_val[0] : out_data[0];
    assign crc_sent     = crc_sent_r;
    assign mrx_take     = evaluate & is_in & ~in_held & cod_in & cod_mrx & mrx_valid;
    wire replay = cfg_execctrl[17] & held_valid & ~((wp | wd) & ~stall) & ~fl_go;
    wire use_set = replay ? held_set : w_setmap;
    wire [4:0]  w_base  = (use_set & ~fl_go) ? set_base : out_base;
    wire [5:0]  w_count = fl_go ? 6'd2 : use_set ? {3'd0, set_count} : out_count;
    wire [31:0] w_mask32 = run32(w_base, w_count);
    // Bypass the shared shifter for OUT PINS and OUT PINDIRS.
    // On a left shift the field leaves from the top, so rotate the
    // unshifted field n bits farther to put its low bit at OUT_BASE.
    // Adding idx works modulo 32 even for a full word. The second
    // Manchester half always uses the original mapping.
    wire [31:0] w_data = fl_go ? {30'd0, cod_tx_level, ~cod_tx_level} :
                         raw_out ? (osr & out_mask) : other;
    wire [4:0]  align = (raw_out & ~out_shiftdir & ~fl_go & ~replay) ? out_base + idx : w_base;
    wire [31:0] w_val32 = rotate_to_pads(replay ? held_data : w_data, align);
    wire        w_ok     = ~stall;

    wire [2:0]  delay_bits = 3'd5 - ss_count;
    wire [31:0] delay_mask = ones({3'd0, delay_bits});
    wire [4:0]  delay_field = ds & delay_mask[4:0];
    wire [4:0]  ss_field = ds >> delay_bits;
    wire [2:0]  ss_data_bits = side_en ? (ss_count - 3'd1) : ss_count;
    wire        ss_active = evaluate & (ss_count != 3'd0) & (~side_en | ds[4]);
    wire [31:0] ss_mask32 = ss_active ? run32(sideset_base, {3'd0, ss_data_bits}) : 32'd0;
    wire [31:0] ss_val32  = rotl32({27'd0, ss_field}, sideset_base);

    wire [31:0] ip_mask = ((wp & w_ok & allow_write) | fl_go | (replay & ~held_dir)) ? w_mask32 : 32'd0;
    wire [31:0] id_mask = ((wd & w_ok & allow_write) | (replay & held_dir)) ? w_mask32 : 32'd0;
    wire [31:0] ss_pins = side_pindir ? 32'd0 : ss_mask32;
    wire [31:0] ss_dirs = side_pindir ? ss_mask32 : 32'd0;

    assign pins_mask = ip_mask | ss_pins;
    assign pins_val  = (w_val32 & ip_mask & ~ss_pins) | (ss_val32 & ss_pins);
    assign dirs_mask = id_mask | ss_dirs;
    assign dirs_val  = (w_val32 & id_mask & ~ss_dirs) | (ss_val32 & ss_dirs);

    // The CRC unit's control pins, 24 to 26, have a narrow path of their own:
    // SET PINS and side-set of an attached machine reach them when the base
    // is one of those three pins, and nothing else does. (Taking them from
    // the general pin write above, for any instruction and any base, cost
    // 1,600 um^2 per machine: three more outputs of two 32-bit rotators.)
    // A base of 24..27 has 110 in its top bits; from 27 nothing lands.
    wire [2:0] cs_m3   = {set_count > 3'd2, set_count > 3'd1, set_count != 3'd0};
    wire [5:0] cs_mask = {3'd0, cs_m3} << set_base[1:0];
    wire [5:0] cs_val  = {3'd0, idx[2:0] & cs_m3} << set_base[1:0];
    wire       cs_on   = crc_attach & wp & w_setmap & w_ok & (set_base[4:2] == 3'b110);
    wire [2:0] cx_m3   = {ss_data_bits > 3'd2, ss_data_bits > 3'd1, ss_data_bits != 3'd0};
    wire [5:0] cx_mask = {3'd0, cx_m3} << sideset_base[1:0];
    wire [5:0] cx_val  = {3'd0, ss_field[2:0] & cx_m3} << sideset_base[1:0];
    wire       cx_on   = crc_attach & ss_active & ~side_pindir & (sideset_base[4:2] == 3'b110);
    wire [2:0] cs_m    = cs_on ? cs_mask[2:0] : 3'd0;
    wire [2:0] cx_m    = cx_on ? cx_mask[2:0] : 3'd0;
    assign crc_pins_mask = cs_m | cx_m;
    assign crc_pins_val  = (cs_val[2:0] & cs_m & ~cx_m) | (cx_val[2:0] & cx_m);

    // The page pins, 27 to 31, the same way and narrower still: SET PINS and
    // side-set reach them when their base is pin 27 itself.
    wire [4:0] ps_m5 = {set_count > 3'd4, set_count > 3'd3, set_count > 3'd2, set_count > 3'd1, set_count != 3'd0};
    wire       ps_on = pages_en & wp & w_setmap & w_ok & (set_base == 5'd27);
    wire [4:0] px_m5 = {ss_data_bits > 3'd4, ss_data_bits > 3'd3, ss_data_bits > 3'd2,
                        ss_data_bits > 3'd1, ss_data_bits != 3'd0};
    wire       px_on = pages_en & ss_active & ~side_pindir & (sideset_base == 5'd27);
    wire [4:0] ps_m  = ps_on ? ps_m5 : 5'd0;
    wire [4:0] px_m  = px_on ? px_m5 : 5'd0;
    assign page_mask = ps_m | px_m;
    assign page_val  = (idx & ps_m & ~px_m) | (ss_field & px_m);

    // INLINE_OUT_EN selects a bit of the zero-extended, shifted word, even
    // outside OUT_COUNT. Index the OSR directly to avoid a second shift in
    // series. For OUT left the low bit of the field is at (32 - count) % 32.
    wire [4:0] sel = cfg_execctrl[23:19];
    wire [4:0] osr_sel = out_shiftdir ? sel : sel - idx;
    wire raw_enable = osr[osr_sel] & ((idx == 0) || (sel < idx));
    wire special_enable = (sel == 0) ? (cod_out ? tx_lvl : crc_send_bit)
                                     : ((sel == 1) & cod_out & ~tx_lvl);
    // MOV uses the post-operation value, before OUT_BASE alignment.
    // MOV PINDIRS (when enabled) and side-set do not use this gate.
    wire mov_pins = measured && op == OP_MOV && hi == 3'd0;
    assign allow_write = !cfg_execctrl[18] ||
                         (mov_pins ? mov_val[sel] : op != OP_OUT ||
                          (raw_out ? raw_enable : special_enable));

    // One retained main write per machine, before pin mapping and before
    // either priority merge. A transparent OUT relinquishes the write on
    // that same edge. Side-set is a separate, non-sticky write. Automatic
    // second Manchester halves remain one-shot events.
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            held_valid <= 1'b0;
            held_data <= 32'd0;
            held_dir <= 1'b0;
            held_set <= 1'b0;
        end else begin
            if (restart || !cfg_execctrl[17] || fl_go)
                held_valid <= 1'b0;
            else if ((wp | wd) && !stall)
                held_valid <= allow_write;
            if (cfg_execctrl[17] && (wp | wd) && !stall) begin
                held_data <= res;
                held_dir <= wd;
                held_set <= w_setmap;
            end
        end
    end

    // ------------------------------------------------ background autopull
    // On a Pico an OUT gets its next word in its own tick only if it ends
    // exactly on the threshold. If it goes past, the word comes a tick later
    // (measured 2026-12-26, pio_refill.py). The count stops at 32.
    wire out_past = measured & evaluate & (op == OP_OUT)
                    & (osr_cnt < pull_thresh) & (osr_cnt_e != pull_thresh);
    wire refill = active & autopull & ~osr_written & (osr_cnt_e >= pull_thresh)
                  & ~out_past & ~tx_empty & ~pop_instr;
    wire [31:0] osr_final     = refill ? tx_data : osr_e;
    wire [5:0]  osr_cnt_final = refill ? 6'd0 : osr_cnt_e;

    assign tx_pop  = pop_instr | refill;
    assign rx_push = push;
    assign rx_data = push_data;
    assign txstall = txstall_r;
    assign rxstall = rxstall_r;

    // X and Y never change together. A decrement writes scr_dec
    // and any other write uses res. Share the data bus and open
    // just the addressed word, as for the FIFO.
    wire [31:0] scratch = (op == OP_JMP) ? scr_dec : res;
`ifdef MIMIC_IHP_CELLS
    wire x_clk, y_clk;
    sg13cmos5l_lgcp_1 u_x_gate (.CLK(clk), .GATE(load_x), .GCLK(x_clk));
    sg13cmos5l_lgcp_1 u_y_gate (.CLK(clk), .GATE(load_y), .GCLK(y_clk));
    wire x_en = 1'b1;
    wire y_en = 1'b1;
`else
    wire x_clk = clk;
    wire y_clk = clk;
    wire x_en = load_x;
    wire y_en = load_y;
`endif
    always @(posedge x_clk or negedge rst_n) begin
        if (!rst_n) x <= 32'd0;
        else if (x_en) x <= scratch;
    end
    always @(posedge y_clk or negedge rst_n) begin
        if (!rst_n) y <= 32'd0;
        else if (y_en) y <= scratch;
    end
`ifdef FORMAL_GATES
    reg [31:0] f_x, f_y;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin f_x <= 32'd0; f_y <= 32'd0; end
        else begin
            if (load_x) f_x <= scratch;
            if (load_y) f_y <= scratch;
        end
    end
    // Stable inputs before each rising edge, as for a FIFO word.
    always @($global_clock) begin
        assert (!(load_x && load_y));
        if ($initstate) assume (!clk && !rst_n);
        else begin
            assume (clk != $past(clk));
            if (clk) assume ($stable({rst_n, en, restart, clkdiv_restart, pad_oe,
                cod_nrzi, cod_stuff, cod_idle, cod_manch, cod_lvl, mrx_valid, mrx_bit,
                force_valid, force_instr, cfg_clkdiv, cfg_execctrl, cfg_shiftctrl,
                cfg_pinctrl, cfg_extctrl, mem_instr, pins, irq, tx_empty, tx_data,
                tx_level, rx_full, rx_level, crc_send, crc_send_bit, cfg_wdt_limit, pages_en}));
            assert (x == f_x && y == f_y);
        end
    end
`endif

    // ------------------------------------------------------ stall watchdog
    // The counter counts completed waits. A limit of zero therefore
    // takes the vector on the first stalled tick. Lowering a live limit
    // below the count takes it on the next tick that still stalls.
    // Compare the halves in parallel. The low half matters only
    // while the two high halves agree.
    wire hi_equal = wdt_cnt[23:12] == cfg_wdt_limit[23:12];
    wire hi_late  = wdt_cnt[23:12] > cfg_wdt_limit[23:12];
    wire lo_due   = wdt_cnt[11:0] >= cfg_wdt_limit[11:0];
    wire wdt_due  = cfg_extctrl[30] ? (hi_equal ? lo_due : hi_late) : wdt_cnt[wdt_log2];
    assign wdt_fire = (evaluate | poll_irq) & stall & wait_stall & wdt_en & wdt_due;

    // ------------------------------------------------------- state update
    wire [8:0]  frac_sum = {1'b0, div_frac} + {1'b0, div_fracval};
    wire [15:0] div_m1   = div_int - 16'd1;

    // EDGESYNC: when the machine's first IN pin changes, the divider is put
    // half a period before its next tick, so that the ticks follow the edges
    // of the line and a receive loop stays in step with a transmitter whose
    // clock is not this chip's. Not on edges the chip itself is driving: a
    // machine that receives and then answers must not retime itself on its
    // own output.
    reg         sync_prev;
    wire        in0_driven = (in_base[4:3] == 2'b00) & pad_oe[in_base[2:0]];
    wire        edge_sync  = edgesync & (in_pins[0] ^ sync_prev) & ~in0_driven;

    // A single instruction slot serves host injection and both EXECs.
    // In MEASURED mode IRQ WAIT retires on the raising edge. The wait
    // and delay belong to the normal stream and survive a force. Even
    // the final poll consumes a tick with no side-set or delay decrement.
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            wait_index <= 3'd0;
            child_blocked <= 1'b0;
        end else begin
            if (measured && evaluate && op == OP_IRQ && hi == 3'd1)
                wait_index <= irqn;
            if (restart || force_valid)
                child_blocked <= 1'b0;
            else if (evaluate)
                child_blocked <= exec_valid & stall & ~wdt_fire;
        end
    end

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            pc <= 5'd0;  isr <= 32'd0;  osr <= 32'd0;
            isr_cnt <= 6'd0;  osr_cnt <= 6'd32;  delay <= 5'd0;
            exec_valid <= 1'b0;  exec_instr <= 16'd0;  forced <= 1'b0;  phase <= 1'b0;
            wdt_cnt <= 24'd0;  div_cnt <= 16'd0;  div_frac <= 8'd0;  div_late <= 1'b0;  sync_prev <= 1'b0;
            cod_rx_level <= 1'b0;  cod_rx_run <= 3'd0;  cod_tx_level <= 1'b0;  cod_tx_run <= 3'd0;
            cod_tx_flip <= 1'b0;
        end else begin
            // free-running fractional clock divider
            if (tick) begin
                div_frac <= frac_sum[7:0];
                // An RP2040 makes a period longer one tick after the carry
                // (verif/silicon/machines.md).
                div_late <= frac_sum[8];
                // A period of 65,536 (INT = 0) has no room for one clock more:
                // the counter would go round and tick at once.
                div_cnt  <= div_m1 + {15'd0, (measured ? div_late : frac_sum[8]) & ~(measured & div_int == 16'd0)};
            end else begin
                div_cnt <= div_cnt - 16'd1;
            end
            sync_prev <= in_pins[0];
            if (edge_sync) begin
                div_cnt <= {1'b0, div_m1[15:1]};
                div_frac <= 8'd0;  div_late <= 1'b0;
            end
            if (clkdiv_restart) begin
                div_cnt <= 16'd0;
                div_frac <= 8'd0;  div_late <= 1'b0;
            end

            if (do_delay)
                delay <= delay - 5'd1;

            if (evaluate || poll_irq) begin
                isr <= isr_n;  isr_cnt <= isr_cnt_n;
                cod_rx_level <= cod_rx_level_n;  cod_rx_run <= cod_rx_run_n;
                cod_tx_level <= cod_tx_level_n;  cod_tx_run <= cod_tx_run_n;
                cod_tx_flip <= cod_tx_flip_n;
                if (stall) begin
                    // LEVELS: there is no "both lines low" between frames to
                    // start the receiving side afresh, so a machine waiting
                    // (for the line to move, or for a flag) does it
                    if (wait_stall & cod_lvl) begin
                        cod_rx_level <= cod_idle;  cod_rx_run <= 3'd0;
                    end
                    if (wdt_fire) begin
                        pc <= wdt_vec;
                        phase <= 1'b0;  exec_valid <= 1'b0;  forced <= 1'b0;
                        wdt_cnt <= 24'd0;
                    end else begin
                        phase <= phase_n;
                        if (!wait_stall)
                            wdt_cnt <= 24'd0;
                        else if (wdt_cnt != 24'hFFFFFF)
                            wdt_cnt <= wdt_cnt + 24'd1;
                    end
                end else begin
                    phase <= phase_n;
                    wdt_cnt <= 24'd0;
                    exec_valid <= exec_new;
                    if (exec_new)
                        exec_instr <= exec_new_instr;
                    // A child of a forced parent inherits its issue permission.
                    forced <= measured && forced && exec_new;
                    // An RP2040 spends the delay of MOV EXEC and OUT EXEC
                    // before the child runs. Its datasheet says it does not.
                    if (!(measured && forced))
                        delay <= ((exec_new && !measured) || (forced && ignore_forced_delay)) ? 5'd0 : delay_field;
                    if (jump)
                        pc <= jump_addr;
                    else if (!exec_valid)
                        pc <= (pc == wrap_top) ? wrap_bottom : pc + 5'd1;
                end
            end

            // An RP2040 looks at the flag on every clock, between ticks and
            // stopped too (verif/silicon/pio_irq_release.py). The wait is over
            // then, and its count with it: the next wait starts from zero.
            if (measured & ~active & ~irq[wait_index]) begin
                phase <= 1'b0;
                if (phase) wdt_cnt <= 24'd0;
            end

            if (active) begin
                osr <= osr_final;
                osr_cnt <= osr_cnt_final;
            end

            // the line coder starts afresh: receiving, while both IN pins are
            // low; sending, while the chip is not driving the first OUT pin
            if (rx_end) begin
                cod_rx_level <= cod_idle;  cod_rx_run <= 3'd0;
            end
            if (flip_due & ~cod_rearm) begin    // also in a tick that is a delay
                cod_tx_flip <= 1'b0;
                if (fl_go) cod_tx_level <= ~cod_tx_level;
            end
            if (out0_off) begin
                cod_tx_level <= cod_idle;  cod_tx_run <= 3'd0;  cod_tx_flip <= 1'b0;
            end

            if (restart) begin
                isr <= 32'd0;  isr_cnt <= 6'd0;  osr_cnt <= 6'd32;  delay <= 5'd0;
                phase <= 1'b0;  exec_valid <= 1'b0;  forced <= 1'b0;  wdt_cnt <= 24'd0;
                cod_rx_level <= cod_idle;  cod_rx_run <= 3'd0;
                cod_tx_level <= cod_idle;  cod_tx_run <= 3'd0;  cod_tx_flip <= 1'b0;
            end

            if (force_valid) begin
                exec_instr <= force_instr;
                exec_valid <= 1'b1;  forced <= 1'b1;
                if (!measured) begin phase <= 1'b0; delay <= 5'd0; end
                wdt_cnt <= 24'd0;
            end
        end
    end

    // ------------------------------------------------------------ outputs
    assign pc_o         = pc;
    assign cur_instr    = measured ? mem_instr : instr;
    assign exec_stalled = forced | (measured & child_blocked);
    assign dbg_x        = x;
    assign dbg_y        = y;
    assign dbg_isr      = isr;
    assign dbg_osr      = osr;
    assign dbg_state    = {4'd0, forced, phase, exec_valid, 4'd0, delay,
                           2'd0, osr_cnt, 2'd0, isr_cnt};

endmodule

`default_nettype wire
