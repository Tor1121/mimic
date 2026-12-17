`default_nettype none
module deadline(input wire clk, input wire scl, input wire data);
    `include "image.vh"

    // One reset edge. Use SM_INSTR semantics to jump to the driver's entry
    // and preload Y through PULL and MOV Y, OSR while disabled.
    reg [2:0] boot = 0;
    wire run = boot == 5;
    always @(posedge clk)
        if (!run) boot <= boot + 1;
    wire [15:0] force_word = boot == 1 ? {11'd0, ENTRY} :
                             boot == 2 ? 16'h80a0 : 16'ha047;
    wire [4:0] pc;
    wire [31:0] x, y, isr, osr, state;
    wire [15:0] div_cnt;
    wire [23:0] wdt_cnt;
    wire [31:0] pv, pm, dv, dm;
    wire [7:0] clear_irq;
    wire [7:0] flags;
    wire [31:0] preload;

    // mimic_core, specialised to a sole writer, normal polarity and no bypass.
    reg [1:0] sync0 = 0, sync1 = 0;
    reg oe = 0, level = 0;
    wire low = oe && !level;
    always @(posedge clk) begin
        sync0 <= {scl, data && !low};
        sync1 <= sync0;
        if (boot != 0) begin
            if (pm[0]) level <= pv[0];
            if (dm[0]) oe <= dv[0];
        end
    end
    mimic_sm dut (
        .clk(clk), .rst_n(boot != 0), .en(run), .restart(1'b0), .clkdiv_restart(1'b0),
        .pad_oe({7'b0, oe}), .cod_nrzi(1'b0), .cod_stuff(3'b0), .cod_idle(1'b0),
        .cod_manch(1'b0), .cod_lvl(1'b0), .mrx_valid(1'b0), .mrx_bit(1'b0),
        .force_valid(boot >= 1 && boot <= 3), .force_instr(force_word),
        .cfg_clkdiv(CLKDIV), .cfg_execctrl(EXECCTRL), .cfg_shiftctrl(SHIFTCTRL),
        .cfg_pinctrl(PINCTRL), .cfg_extctrl(EXTCTRL), .cfg_wdt_limit(24'd0),
        .dbg_x(x), .dbg_y(y), .dbg_isr(isr), .dbg_osr(osr), .dbg_state(state),
        .div_cnt(div_cnt), .wdt_cnt(wdt_cnt),
        .pc_o(pc), .mem_instr(ROM[16*pc +: 16]),
        .pins({8'd0, flags, 14'd0, sync1}), .irq(flags), .irq_clr(clear_irq),
        .tx_empty(run), .tx_data(preload), .tx_level(4'd0), .rx_full(1'b0),
        .rx_level(4'd0), .crc_send(1'b0), .crc_send_bit(1'b0), .pages_en(1'b0),
        .pins_val(pv), .pins_mask(pm), .dirs_val(dv), .dirs_mask(dm)
    );

`ifdef I2C
    `include "i2c.vh"
`else
    `include "onewire.vh"
`endif
endmodule
