// The clock divider of a state machine (src/mimic_sm.v), stated from the
// outside: how far apart are two ticks? Proven for every sequence of settings,
// also when CLKDIV or PIO_COMPAT changes while the machine runs (divider.sby).
//
// docs/registers.md, SM_CLKDIV: a tick starts a period of INT clocks (65,536
// for INT = 0), one more when the fraction carries. So the next tick comes
// INT or INT + 1 clocks later, with the INT that was set at the first tick.
// Never sooner: a period that is short by one clock is a wrong bit on a wire.
// CLKDIV_RESTART and EDGESYNC move the next tick on purpose and start afresh.
`default_nettype none
module divider_check (
    input wire clk, rst_n, en, restart, clkdiv_restart, force_valid,
    input wire [7:0] pad_oe, irq,
    input wire [15:0] force_instr, mem_instr, pads_now,
    input wire [3:0] pio_options,
    input wire [31:0] cfg_clkdiv, cfg_execctrl, cfg_pinctrl, cfg_extctrl, pins
);
    wire tick, edge_sync;
    wire [15:0] div_cnt;
    mimic_sm dut (.clk(clk), .rst_n(rst_n), .en(en), .restart(restart),
        .clkdiv_restart(clkdiv_restart), .force_valid(force_valid), .force_instr(force_instr),
        .pad_oe(pad_oe), .irq(irq), .mem_instr(mem_instr), .pads_now(pads_now), .pins(pins),
        .pio_options(pio_options), .cfg_clkdiv(cfg_clkdiv), .cfg_execctrl(cfg_execctrl),
        .cfg_pinctrl(cfg_pinctrl), .cfg_extctrl(cfg_extctrl),
        .tick(tick), .edge_sync(edge_sync), .div_cnt(div_cnt));

    // docs/registers.md: with INT = 0 the fraction must be 0
    always @* assume (cfg_clkdiv[31:16] != 0 || cfg_clkdiv[15:8] == 0);

    reg [16:0] since = 0, least = 1;   // clocks since the last tick; what its period must be
    reg known = 0;                     // there was a tick, and nothing has moved the next one
    wire [16:0] int_now = cfg_clkdiv[31:16] == 0 ? 17'd65536 : {1'b0, cfg_clkdiv[31:16]};
    initial assume (!rst_n);
    reg started = 0;
    always @(posedge clk) begin
        started <= 1;
        if (started) assume (rst_n);
        if (rst_n) begin
            if (clkdiv_restart || edge_sync) known <= 0;
            else if (tick) known <= 1;
            if (tick) begin since <= 1; least <= int_now; end
            else since <= since + 1;
            if (known) begin
                if (tick) assert (since >= least);           // never early
                assert (since <= least + 1);                 // never later than one extra clock
                // how the counter stands to the two (for the induction)
                assert (since + div_cnt == least || since + div_cnt == least + 1);
                assert (least != 0 && least <= 65536);
            end
        end
        cover (known && tick && least == 3 && since == 4);
        cover (known && tick && least == 3 && since == 3);
    end
endmodule
