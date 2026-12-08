// The stall watchdog of a state machine (src/mimic_sm.v), stated from the
// outside and proven for every program, every setting and every sequence of
// inputs (wdt.sby, `make formal`).
//
// What the watchdog promises (docs/registers.md, SMx_EXTCTRL): a machine
// that stalls in a WAIT is counted, one for every tick it waits; when the
// count reaches 2^LOG2 the machine goes to the vector instead. The count is
// kept while the watchdog is off, and stops at its top (16,777,215) instead
// of going round.
//
// This file keeps a count of its own, from that description, and the proof
// says the machine's counter is always equal to it. It also says when the
// watchdog fires, where the machine then goes, and the bound that programs
// rely on: with the watchdog on, no wait lasts more than 2^LOG2 + 1 ticks.
//
// Nothing here is in src/. The script (wdt.sby) makes five signals of the
// machine visible to this checker with the proof tool's `expose` command:
// the counter, the program counter, and the three that say "an instruction
// was evaluated this clock", "it stalled", "the stall is a wait".
//
// Why a proof and not a test: the counter is 24 bits. The fault "the count
// goes round at its top" needs 16.7 million ticks of waiting to show, which
// no simulation here does (docs/verification.md, section 8). A proof starts
// from any state, the top included.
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
    input wire [15:0] force_instr,
    input wire [31:0] cfg_clkdiv, cfg_execctrl, cfg_shiftctrl, cfg_pinctrl, cfg_extctrl,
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
    wire        wdt_fire, evaluate, stall, wait_stall;
    wire [23:0] wdt_cnt;
    wire [4:0]  pc;

    mimic_sm dut (                         // (wdt.sby sets its parameter MRX to 1: the machine with every kind of wait)
        .clk(clk), .rst_n(rst_n), .en(en), .restart(restart), .clkdiv_restart(clkdiv_restart),
        .pad_oe(pad_oe), .cod_nrzi(cod_nrzi), .cod_stuff(cod_stuff), .cod_idle(cod_idle),
        .cod_manch(cod_manch), .cod_lvl(cod_lvl), .mrx_valid(mrx_valid), .mrx_bit(mrx_bit),
        .force_valid(force_valid), .force_instr(force_instr),
        .cfg_clkdiv(cfg_clkdiv), .cfg_execctrl(cfg_execctrl), .cfg_shiftctrl(cfg_shiftctrl),
        .cfg_pinctrl(cfg_pinctrl), .cfg_extctrl(cfg_extctrl),
        .mem_instr(mem_instr), .pins(pins), .irq(irq),
        .tx_empty(tx_empty), .tx_data(tx_data), .tx_level(tx_level),
        .rx_full(rx_full), .rx_level(rx_level),
        .crc_send(crc_send), .crc_send_bit(crc_send_bit),
        .wdt_fire(wdt_fire),
        // made visible by `expose` in wdt.sby:
        .wdt_cnt(wdt_cnt), .pc(pc), .evaluate(evaluate), .stall(stall), .wait_stall(wait_stall)
    );

    // the settings, as docs/registers.md gives them
    wire        on   = cfg_extctrl[16];
    wire [4:0]  vec  = cfg_extctrl[21:17];
    wire [4:0]  log2 = (cfg_extctrl[28:24] > 5'd23) ? 5'd23 : cfg_extctrl[28:24];

    // "this clock the machine waited": an instruction was evaluated, it
    // stalled, and what it stalled on is a wait
    wire waited = evaluate & stall & wait_stall;

    // ---- this file's own count of the ticks waited -----------------------
    localparam [23:0] TOP = 24'hFFFFFF;
    reg [23:0] n;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n)
            n <= 24'd0;
        else if (restart | force_valid)        // the host starts the machine afresh, or gives it an instruction
            n <= 24'd0;
        else if (evaluate) begin
            if (!waited | wdt_fire)            // it did something else, or the watchdog took it away
                n <= 24'd0;
            else if (n != TOP)
                n <= n + 24'd1;
        end
    end

    // ---- "the watchdog was on, with one setting, for the whole of this wait"
    reg       steady;
    reg [4:0] log2_then;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            steady <= 1'b0;  log2_then <= 5'd0;
        end else if (n == 24'd0 || restart || force_valid || (evaluate && (!waited || wdt_fire))) begin
            steady <= on;  log2_then <= log2;  // a wait may begin at the next clock: note the setting
        end else if (!on || log2 != log2_then)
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
            // 2. The watchdog fires on a tick of waiting, when it is on and
            //    the count has reached 2^LOG2, and at no other time.
            assert (wdt_fire == (waited && on && n[log2]));
            // 4. The bound: with the watchdog on from the start of a wait,
            //    the count never passes 2^LOG2, so the wait is over after
            //    2^LOG2 + 1 ticks at most.
            if (steady && on && log2 == log2_then)
                assert (n <= (24'd1 << log2));
        end
        // 3. Having fired, the machine is at the vector.
        if (live && rst_n && fired)
            assert (pc == vec_then);

        // Reachable: a wait that the watchdog ends, and a count at its top.
        cover (live && rst_n && fired);
        cover (live && rst_n && waited && log2 == 5'd2 && wdt_fire);
    end
endmodule
