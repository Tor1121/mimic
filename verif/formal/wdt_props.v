// The stall watchdog of a state machine (src/mimic_sm.v), stated from the
// outside and proven for every program, every setting and every sequence of
// inputs (wdt.sby, `make formal`).
//
// What the watchdog promises (docs/registers.md, SMx_EXTCTRL): a machine
// that stalls in a WAIT is counted, one for every tick it waits; when the
// count reaches 2^LOG2 or the selected literal limit it takes the vector. The count is
// kept while the watchdog is off, and stops at its top (16,777,215) instead
// of going round.
//
// This file keeps a count of its own, from that description, and the proof
// says the machine's counter is always equal to it. It also says when the
// watchdog fires, where the machine then goes, and the bound that programs
// rely on: with a fixed setting no wait lasts beyond the limit plus one.
//
// Nothing here is in src/. The script (wdt.sby) makes nine signals of the
// machine visible to this checker with the proof tool's `expose` command:
// the counter, the program counter, four about an IRQ WAIT, and the three that say "an instruction
// was evaluated this clock", "it stalled", "the stall is a wait".
//
// Why a proof and not a test: the counter is 24 bits. The fault "the count
// goes round at its top" needs 16.7 million ticks of waiting to show, which
// no simulation here does (docs/verification.md, section 8). A proof starts
// from any state, the top included.
//
// The task `measured` proves the same with PIO_COMPAT free to change at any
// time, MEASURED included. There an IRQ WAIT is left as soon as its flag is
// low, between two ticks too. The next wait then starts a count of its own.
// Without this task the old count went on into the next wait
// (verif/line_review/README.md, fault 1).
`default_nettype none

module wdt_check (
    input wire        clk,
    input wire        rst_n,
    input wire        en, restart, clkdiv_restart,
    input wire [7:0]  pad_oe,
    input wire        cod_nrzi,
    input wire [2:0]  cod_stuff,
    input wire        cod_idle, cod_manch, cod_lvl, mrx_valid, mrx_bit,
    input wire        force_valid,
    input wire [3:0]  pio_options,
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
    wire        wdt_fire, evaluate, stall, wait_stall, poll_irq, phase, active;
    wire [2:0]  wait_index;
    wire [23:0] wdt_cnt;
    wire [4:0]  pc;

    mimic_sm dut (                         // (wdt.sby sets its parameter MRX to 1: the machine with every kind of wait)
        .clk(clk), .rst_n(rst_n), .en(en), .restart(restart), .clkdiv_restart(clkdiv_restart),
        .pad_oe(pad_oe), .cod_nrzi(cod_nrzi), .cod_stuff(cod_stuff), .cod_idle(cod_idle),
        .cod_manch(cod_manch), .cod_lvl(cod_lvl), .mrx_valid(mrx_valid), .mrx_bit(mrx_bit),
        .force_valid(force_valid), .force_instr(force_instr), .pio_options(pio_options),
        .cfg_clkdiv(cfg_clkdiv), .cfg_execctrl(cfg_execctrl), .cfg_shiftctrl(cfg_shiftctrl),
        .cfg_pinctrl(cfg_pinctrl), .cfg_extctrl(cfg_extctrl), .cfg_wdt_limit(cfg_wdt_limit),
        .mem_instr(mem_instr), .pins(pins), .irq(irq),
        .tx_empty(tx_empty), .tx_data(tx_data), .tx_level(tx_level),
        .rx_full(rx_full), .rx_level(rx_level),
        .crc_send(crc_send), .crc_send_bit(crc_send_bit),
        .wdt_fire(wdt_fire),
        // made visible by `expose` in wdt.sby:
        .wdt_cnt(wdt_cnt), .pc(pc), .evaluate(evaluate), .stall(stall), .wait_stall(wait_stall),
        .poll_irq(poll_irq), .phase(phase), .wait_index(wait_index), .active(active)
    );

    // the settings, as docs/registers.md gives them
    wire        on   = cfg_extctrl[16];
    wire [4:0]  vec  = cfg_extctrl[21:17];
    wire [4:0]  log2 = (cfg_extctrl[28:24] > 5'd23) ? 5'd23 : cfg_extctrl[28:24];
    wire        exact = cfg_extctrl[30];
    wire [23:0] limit = exact ? cfg_wdt_limit : (24'd1 << log2);

    // "this clock the machine waited": an instruction was evaluated, it
    // stalled, and what it stalled on is a wait; or it looked at the flag of
    // an IRQ WAIT it has already raised, and the flag is still up
    wire flag   = irq[wait_index];
    wire waited = (evaluate & stall & wait_stall) | (poll_irq & flag);
`ifdef MEASURED
    wire over   = pio_options[2] & phase & ~active & ~flag;   // left between two ticks
`else
    wire over   = 1'b0;
`endif

    // ---- this file's own count of the ticks waited -----------------------
    localparam [23:0] TOP = 24'hFFFFFF;
    reg [23:0] n;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n)
            n <= 24'd0;
        else if (restart | force_valid)        // the host starts the machine afresh, or gives it an instruction
            n <= 24'd0;
        else if (over)
            n <= 24'd0;
        else if (evaluate | poll_irq) begin
            if (!waited | wdt_fire)            // it did something else, or the watchdog took it away
                n <= 24'd0;
            else if (n != TOP)
                n <= n + 24'd1;
        end
    end

    // ---- "the watchdog was on, with one setting, for the whole of this wait"
    reg       steady;
    reg [23:0] limit_then;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            steady <= 1'b0;  limit_then <= 24'd0;
        end else if (n == 24'd0 || restart || force_valid || over || ((evaluate || poll_irq) && (!waited || wdt_fire))) begin
            steady <= on;  limit_then <= limit;
        end else if (!on || limit != limit_then)
            steady <= 1'b0;
    end

    // ---- reset first, then none ------------------------------------------
    reg past_valid = 1'b0, live = 1'b0;
    reg       fired;
    reg [4:0] vec_then;
    initial assume (!rst_n);
    always @(posedge clk) begin
        past_valid <= 1'b1;
        live       <= past_valid && rst_n;
        fired      <= wdt_fire;
        vec_then   <= vec;
        if (past_valid) assume (rst_n);

        if (rst_n) begin
            // 1. The machine's counter is the number of ticks waited.
            assert (wdt_cnt == n);
            // 2. Include changes during a wait. The original bit test
            //    still applies in LOG2 mode, even above the threshold.
            if (exact) assert (wdt_fire == (waited && on && n >= cfg_wdt_limit));
            else       assert (wdt_fire == (waited && on && n[log2]));
            // 4. With an unchanged limit, the count never passes it.
            if (steady && on && limit == limit_then)
                assert (n <= limit);
        end
        // 3. Having fired, the machine is at the vector.
        if (live && rst_n && fired)
            assert (pc == vec_then);

        // Reachable: a wait that the watchdog ends, and a count at its top.
        cover (live && rst_n && fired);
        cover (live && rst_n && waited && !exact && log2 == 5'd2 && wdt_fire);
        cover (live && rst_n && steady && exact && n == 24'd6 && limit == 24'd6 && wdt_fire);
    end
endmodule
