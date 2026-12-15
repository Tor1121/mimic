// docs/isa.md, tick sequencing and defined behaviour. Machine 0 with MRX.
`default_nettype none

module sm_check (
    input wire        clk,
    input wire        rst_n,
    input wire        en, restart, clkdiv_restart,
    input wire [7:0]  pad_oe,
    input wire        cod_nrzi,
    input wire [2:0]  cod_stuff,
    input wire        cod_idle, cod_manch, cod_lvl, mrx_valid, mrx_bit,
    input wire        force_valid,
    input wire [15:0] force_instr,
    input wire [31:0] cfg_clkdiv, cfg_execctrl, cfg_shiftctrl, cfg_pinctrl, cfg_extctrl,
    input wire [23:0] cfg_wdt_limit,
    input wire [15:0] mem_instr,
    input wire [31:0] pins,
    input wire [7:0]  irq,
    input wire        tx_empty,
    input wire [31:0] tx_data,
    input wire [3:0]  tx_level,
    input wire        rx_full,
    input wire [3:0]  rx_level,
    input wire        crc_send, crc_send_bit
);
    wire [31:0] x, y, osr, isr, state;
    wire [15:0] ins, div_cnt;
    wire [4:0] pc;
    wire stall, wdt_fire, tx_pop, rx_push, rxstall, crc_sent, mrx_take;
    wire [7:0] irq_clr;
    mimic_sm dut (
        .clk(clk), .rst_n(rst_n), .en(en), .restart(restart), .clkdiv_restart(clkdiv_restart),
        .pad_oe(pad_oe), .cod_nrzi(cod_nrzi), .cod_stuff(cod_stuff), .cod_idle(cod_idle),
        .cod_manch(cod_manch), .cod_lvl(cod_lvl), .mrx_valid(mrx_valid), .mrx_bit(mrx_bit),
        .force_valid(force_valid), .force_instr(force_instr),
        .cfg_clkdiv(cfg_clkdiv), .cfg_execctrl(cfg_execctrl), .cfg_shiftctrl(cfg_shiftctrl),
        .cfg_pinctrl(cfg_pinctrl), .cfg_extctrl(cfg_extctrl),
        .cfg_wdt_limit(cfg_wdt_limit),
        .mem_instr(mem_instr), .pins(pins), .irq(irq),
        .tx_empty(tx_empty), .tx_data(tx_data), .tx_level(tx_level),
        .rx_full(rx_full), .rx_level(rx_level),
        .crc_send(crc_send), .crc_send_bit(crc_send_bit),
        .wdt_fire(wdt_fire),
        .stall(stall), .div_cnt(div_cnt), .pc_o(pc), .cur_instr(ins),
        .dbg_x(x), .dbg_y(y), .dbg_osr(osr), .dbg_isr(isr), .dbg_state(state),
        .tx_pop(tx_pop), .rx_push(rx_push), .rxstall(rxstall),
        .crc_sent(crc_sent), .mrx_take(mrx_take), .irq_clr(irq_clr)
    );

    wire forced = state[27], injected = state[25];
    wire [4:0] delay = state[20:16];
    wire [5:0] ic = state[5:0], oc = state[13:8];
    wire [2:0] op = ins[15:13], dst = ins[7:5];
    wire [4:0] arg = ins[4:0];
    wire [5:0] count = arg == 0 ? 32 : arg;
    wire [5:0] push_at = cfg_shiftctrl[24:20] ? cfg_shiftctrl[24:20] : 32;
    wire [5:0] pull_at = cfg_shiftctrl[29:25] ? cfg_shiftctrl[29:25] : 32;
    wire auto_pull = cfg_shiftctrl[17];
    wire run = forced || (en && div_cnt == 0);
    wire waiting = run && !forced && delay != 0;
    wire issue = run && !waiting;
    wire plain = !cfg_extctrl[14];
    wire exec = (op == 3 && dst == 7) || (op == 5 && dst == 4);
    wire [4:0] ticks = ins[12:8] & (5'h1f >> cfg_pinctrl[31:29]);
    wire [4:0] advance = injected ? pc : pc == cfg_execctrl[16:12] ?
                         cfg_execctrl[11:7] : pc + 5'd1;
    wire [7:0] conditions = {oc < pull_at, pins[cfg_execctrl[28:24]],
                             x != y, |y, !y, |x, !x, 1'b1};
    wire send = issue && op == 3 && arg == 1 && plain && cfg_extctrl[12] && crc_send;
    wire blocked_in = issue && op == 2 && plain && cfg_shiftctrl[16] &&
                      ({1'b0,ic} + count >= push_at) && rx_full;
    wire refill = auto_pull && oc >= pull_at && !tx_empty;

    // OUT can only draw from the pre-tick word, even on a refill.
    wire normal_out = issue && op == 3 && plain && !send &&
                      (!auto_pull || oc < pull_at);
    wire right = cfg_shiftctrl[19];
    wire [31:0] field = right ? osr & (32'hffffffff >> (32-count))
                              : osr >> (32-count);
    wire [31:0] remainder = right ? osr >> count : osr << count;
    wire [6:0] used = oc + count;
    wire fetch = auto_pull && used >= pull_at && !tx_empty;

    reg live = 0;
    initial assume (!rst_n);
    always @(posedge clk) begin
        live <= 1;
        if (live) begin
            assume (rst_n);
            assert (ic <= 32 && oc <= 32);
            if (!injected) assert (ins == mem_instr);
            if (waiting || !run) assert (!rx_push && !stall && !crc_sent);
            if (waiting) assert (tx_pop == refill);
            if (blocked_in) assert (stall && !rx_push && rxstall);
            if (issue && op == 1 && ins[6:5] == 2) begin
                assert (stall == (irq[arg[2:0]] != ins[7]));
                assert (irq_clr == (ins[7] && !stall ? 8'b1 << arg[2:0] : 0));
            end
            if (issue && op == 2 && ins[7:0] == 1 && !plain && cod_manch && !mrx_valid)
                assert (stall && !mrx_take);
            if (issue && op == 3 && plain && !send && auto_pull && oc >= pull_at)
                assert (stall && tx_pop == !tx_empty);
            if (normal_out) assert (!stall && tx_pop == fetch);
            if (send) assert (!stall && crc_sent && tx_pop == refill);

            if (!$past(rst_n)) begin
                assert ({pc,x,y,isr,osr,ic,delay,injected} == 0 && oc == 32);
            end else begin
                if ($past(force_valid && !restart))
                    assert (forced && injected && ins == $past(force_instr) && delay == 0);
                if ($past(!run || waiting || (stall && !wdt_fire)))
                    assert (pc == $past(pc));
                if ($past(issue && op == 0 && plain)) begin
                    assert (pc == $past(conditions[dst] ? arg : advance));
                    if ($past(dst == 2)) assert (x == $past(x) - 1);
                    if ($past(dst == 4)) assert (y == $past(y) - 1);
                end
                if ($past(issue && !stall && op != 0 &&
                          !((op == 3 || op == 5) && dst == 5)))
                    assert (pc == $past(advance));
                if (!$past(restart || force_valid)) begin
                    if ($past(waiting)) assert (delay == $past(delay) - 1);
                    if ($past(issue && !stall))
                        assert (delay == $past(exec ? 5'd0 : ticks));
                end
                if (!$past(restart)) begin
                    if ($past(normal_out)) begin
                        if ($past(dst == 1)) assert (x == $past(field));
                        if ($past(dst == 2)) assert (y == $past(field));
                        assert (osr == $past(fetch ? tx_data : remainder));
                        assert (oc == $past(fetch ? 0 : used > 32 ? 32 : used));
                    end
                    if ($past(blocked_in)) assert ({isr,ic} == $past({isr,ic}));
                    if ($past(waiting && refill))
                        assert (osr == $past(tx_data) && oc == 0);
                    if ($past(issue && op == 4 && ins[7:0] == 'h80 && tx_empty))
                        assert ({osr,oc} == $past(auto_pull && oc == 0 ?
                                                {osr,oc} : {x,6'd0}));
                    if ($past(issue && op == 4 && ins[7:0] == 0 && rx_full))
                        assert ({isr,ic} == 0 && $past(rxstall && !rx_push && !stall));
                    if ($past(send && !refill)) assert ({osr,oc} == $past({osr,oc}));
`ifdef SEND_HOLD
                    if ($past(send)) assert ({osr,oc} == $past({osr,oc}));
`endif
                end
            end
            cover (issue && op == 0 && dst == 2 && plain && !x);
            cover (normal_out && oc < 32 && used > 32 && fetch && dst == 1);
            cover (blocked_in);
            cover (waiting && refill);
            cover (send && refill);
            cover (forced && !en && stall);
        end
    end
endmodule
