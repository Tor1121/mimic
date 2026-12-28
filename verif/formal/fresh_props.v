// Does anything of an earlier program reach the next one?
//
// Two copies of a state machine with the same settings and inputs. Their
// registers are arbitrary and different: whatever two earlier programs left
// behind. Both are started as the host library does it (Host.sm_init: stop,
// SM_RESTART, CLKDIV_RESTART, `jmp`). X, Y and OSR are the ones a program may
// find as they were, so they are the same in both. After the restart every
// register that can still matter must be equal in the two.
//
// Not compared, because nothing reads them until they are written again:
// the slot of an EXEC (exec_valid is 0), the flag number of an IRQ WAIT
// (phase is 0) and a held word from the host (held_valid is 0).
//
// Without the last two lines of the restart in src/mimic_sm.v the five
// registers of the line coder (cod_*) differ. Then a machine stopped in the
// middle of a Manchester bit wrote the bit's second half to the next
// program's pins (sw/tests/test_clear.py).
`default_nettype none
module fresh_check (
    input wire clk, en,
    input wire [7:0] pad_oe, irq,
    input wire cod_nrzi, cod_idle, cod_manch, cod_lvl, mrx_valid, mrx_bit,
    input wire [2:0] cod_stuff,
    input wire [3:0] pio_options,
    input wire [31:0] cfg_clkdiv, cfg_execctrl, cfg_shiftctrl, cfg_pinctrl, cfg_extctrl,
    input wire [23:0] cfg_wdt_limit,
    input wire [15:0] mem_instr, pads_now,
    input wire [31:0] pins, tx_data,
    input wire [3:0] tx_level, rx_level,
    input wire tx_empty, rx_full, crc_send, crc_send_bit, pages_en
);
    reg [3:0] t = 0;
    always @(posedge clk) if (t != 15) t <= t + 1;
    wire restart = t == 1, div_restart = t == 2, inject = t == 3;
    wire on = en && t >= 6;
    wire [31:0] xa, xb, ya, yb, oa, ob, ia, ib, sa, sb, pva, pvb, pma, pmb, dva, dvb, dma, dmb, rda, rdb;
    wire [7:0] isa, isb, ica, icb;
    wire [4:0] pca, pcb, pga, pgb, pna, pnb;
    wire [2:0] cva, cvb, cma, cmb;
    wire [9:0] fa, fb;
    wire [31:0] a_isr, b_isr;
    wire [31:0] a_osr, b_osr;
    wire [5:0] a_isr_cnt, b_isr_cnt;
    wire [5:0] a_osr_cnt, b_osr_cnt;
    wire [4:0] a_delay, b_delay;
    wire [0:0] a_exec_valid, b_exec_valid;
    wire [0:0] a_forced, b_forced;
    wire [0:0] a_phase, b_phase;
    wire [23:0] a_wdt_cnt, b_wdt_cnt;
    wire [15:0] a_div_cnt, b_div_cnt;
    wire [7:0] a_div_frac, b_div_frac;
    wire [0:0] a_div_late, b_div_late;
    wire [0:0] a_sync_prev, b_sync_prev;
    wire [0:0] a_cod_rx_level, b_cod_rx_level;
    wire [2:0] a_cod_rx_run, b_cod_rx_run;
    wire [0:0] a_cod_tx_level, b_cod_tx_level;
    wire [2:0] a_cod_tx_run, b_cod_tx_run;
    wire [0:0] a_cod_tx_flip, b_cod_tx_flip;
    wire [0:0] a_held_valid, b_held_valid;
    `define COPY(name, x, y, o, i, s, pv, pm, dv, dm, rd, is, ic, pc, pg, pn, cv, cm, f) \
    mimic_sm name (.clk(clk), .rst_n(1'b1), .en(on), .restart(restart), .clkdiv_restart(div_restart), \
        .force_valid(inject), .force_instr(16'd0), .pad_oe(pad_oe), .irq(irq), .cod_nrzi(cod_nrzi), \
        .cod_idle(cod_idle), .cod_manch(cod_manch), .cod_lvl(cod_lvl), .cod_stuff(cod_stuff), \
        .mrx_valid(mrx_valid), .mrx_bit(mrx_bit), .pio_options(pio_options), .cfg_clkdiv(cfg_clkdiv), \
        .cfg_execctrl(cfg_execctrl), .cfg_shiftctrl(cfg_shiftctrl), .cfg_pinctrl(cfg_pinctrl), \
        .cfg_extctrl(cfg_extctrl), .cfg_wdt_limit(cfg_wdt_limit), .mem_instr(mem_instr), \
        .pads_now(pads_now), .pins(pins), .tx_data(tx_data), .tx_level(tx_level), .rx_level(rx_level), \
        .tx_empty(tx_empty), .rx_full(rx_full), .crc_send(crc_send), .crc_send_bit(crc_send_bit), \
        .pages_en(pages_en), .dbg_x(x), .dbg_y(y), .dbg_osr(o), .dbg_isr(i), .dbg_state(s), \
        .pins_val(pv), .pins_mask(pm), .dirs_val(dv), .dirs_mask(dm), .rx_data(rd), .irq_set(is), .irq_clr(ic), \
        .pc_o(pc), .page_val(pg), .page_mask(pn), .crc_pins_val(cv), .crc_pins_mask(cm), \
        .tx_pop(f[0]), .rx_push(f[1]), .mrx_take(f[2]), .crc_step(f[3]), .crc_step_bit(f[4]), \
        .crc_sent(f[5]), .txstall(f[6]), .rxstall(f[7]), .wdt_fire(f[8]), .exec_stalled(f[9]), \
        .isr(name``_isr), .osr(name``_osr), .isr_cnt(name``_isr_cnt), .osr_cnt(name``_osr_cnt), \
        .delay(name``_delay), .exec_valid(name``_exec_valid), .forced(name``_forced), .phase(name``_phase), \
        .wdt_cnt(name``_wdt_cnt), .div_cnt(name``_div_cnt), .div_frac(name``_div_frac), .div_late(name``_div_late), \
        .sync_prev(name``_sync_prev), .cod_rx_level(name``_cod_rx_level), .cod_rx_run(name``_cod_rx_run), .cod_tx_level(name``_cod_tx_level), \
        .cod_tx_run(name``_cod_tx_run), .cod_tx_flip(name``_cod_tx_flip), .held_valid(name``_held_valid))
    `COPY(a, xa, ya, oa, ia, sa, pva, pma, dva, dma, rda, isa, ica, pca, pga, pna, cva, cma, fa);
    `COPY(b, xb, yb, ob, ib, sb, pvb, pmb, dvb, dmb, rdb, isb, icb, pcb, pgb, pnb, cvb, cmb, fb);

    always @* begin
        if (t == 0) assume (!sa[25] && !sb[25]);   // stopped, and no word from the host on its way
        if (t == 4) assume (xa == xb && ya == yb && oa == ob && ia == ib);
        if (t < 5) assume (tx_empty);                // the library empties the queues
    end
    // settings stay as they are; the library sets them before the restart
    reg [226:0] was;
    wire [226:0] now = {pio_options, cfg_clkdiv, cfg_execctrl, cfg_shiftctrl, cfg_pinctrl, cfg_extctrl,
        cfg_wdt_limit, cod_nrzi, cod_idle, cod_manch, cod_lvl, cod_stuff, pages_en};
    always @(posedge clk) begin was <= now; if (t != 0) assume (was == now); end

    // Equal registers and equal inputs give equal behaviour for ever.
    always @* if (t == 6) begin
        same_pc:  assert (pca == pcb);
        same_x_y: assert (xa == xb && ya == yb);
        same_isr: assert (a_isr == b_isr);
        same_osr: assert (a_osr == b_osr);
        same_isr_cnt: assert (a_isr_cnt == b_isr_cnt);
        same_osr_cnt: assert (a_osr_cnt == b_osr_cnt);
        same_delay: assert (a_delay == b_delay);
        same_exec_valid: assert (a_exec_valid == b_exec_valid);
        same_forced: assert (a_forced == b_forced);
        same_phase: assert (a_phase == b_phase);
        same_wdt_cnt: assert (a_wdt_cnt == b_wdt_cnt);
        same_div_cnt: assert (a_div_cnt == b_div_cnt);
        same_div_frac: assert (a_div_frac == b_div_frac);
        same_div_late: assert (a_div_late == b_div_late);
        same_sync_prev: assert (a_sync_prev == b_sync_prev);
        same_cod_rx_level: assert (a_cod_rx_level == b_cod_rx_level);
        same_cod_rx_run: assert (a_cod_rx_run == b_cod_rx_run);
        same_cod_tx_level: assert (a_cod_tx_level == b_cod_tx_level);
        same_cod_tx_run: assert (a_cod_tx_run == b_cod_tx_run);
        same_cod_tx_flip: assert (a_cod_tx_flip == b_cod_tx_flip);
        same_held_valid: assert (a_held_valid == b_held_valid);
        no_child: assert (!a_exec_valid && fa[9] == fb[9]);
    end
endmodule
