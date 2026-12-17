// SPDX-License-Identifier: Apache-2.0
// A physical pad outside the configured output windows must never
// receive a write. Check membership by distance on a circle of 32 pins.
// This also covers forced instructions, stalls and independent side-set.
`default_nettype none
module pin_plan (
    input wire clk, rst_n, en, restart, clkdiv_restart,
    input wire [7:0] pad_oe, irq,
    input wire cod_nrzi, cod_idle, cod_manch, cod_lvl, mrx_valid, mrx_bit,
    input wire [2:0] cod_stuff,
    input wire force_valid, tx_empty, rx_full, crc_send, crc_send_bit, pages_en,
    input wire [15:0] force_instr, mem_instr,
    input wire [31:0] cfg_clkdiv, cfg_execctrl, cfg_shiftctrl, cfg_pinctrl, cfg_extctrl,
    input wire [31:0] pins, tx_data,
    input wire [23:0] cfg_wdt_limit,
    input wire [3:0] tx_level, rx_level, pad
);
    wire [31:0] levels, directions;
    wire pending;
    mimic_sm dut (
        .cod_tx_flip(pending),
        .clk(clk), .rst_n(rst_n), .en(en), .restart(restart), .clkdiv_restart(clkdiv_restart),
        .pad_oe(pad_oe), .irq(irq), .cod_nrzi(cod_nrzi), .cod_idle(cod_idle), .cod_stuff(cod_stuff),
        .cod_manch(cod_manch), .cod_lvl(cod_lvl), .mrx_valid(mrx_valid), .mrx_bit(mrx_bit),
        .force_valid(force_valid), .force_instr(force_instr), .mem_instr(mem_instr),
        .cfg_clkdiv(cfg_clkdiv), .cfg_execctrl(cfg_execctrl), .cfg_shiftctrl(cfg_shiftctrl),
        .cfg_pinctrl(cfg_pinctrl), .cfg_extctrl(cfg_extctrl),
        .cfg_wdt_limit(cfg_wdt_limit), .pins(pins), .tx_empty(tx_empty), .tx_data(tx_data),
        .tx_level(tx_level), .rx_full(rx_full), .rx_level(rx_level), .crc_send(crc_send),
        .crc_send_bit(crc_send_bit), .pages_en(pages_en), .pins_mask(levels), .dirs_mask(directions)
    );

    // A pending Manchester half can outlive the coder enable. Fix just
    // that setting for this static check, allowing all other inputs to vary.
    initial assume (!rst_n);
    (* anyconst *) reg coder;
    always @* assume (coder == cfg_extctrl[14]);

    wire [4:0] from_out = {1'b0, pad} - cfg_pinctrl[4:0];
    wire [4:0] from_set = {1'b0, pad} - cfg_pinctrl[9:5];
    wire [4:0] from_side = {1'b0, pad} - cfg_pinctrl[14:10];
    wire [5:0] side_index = {1'b0, from_side} + {5'd0, cfg_execctrl[30]};
    wire in_out = {1'b0, from_out} < cfg_pinctrl[25:20] || (coder && from_out < 2);
    wire in_set = from_set < 5 && from_set < {2'd0, cfg_pinctrl[28:26]};
    wire in_side = side_index < 5 && side_index < {3'd0, cfg_pinctrl[31:29]}
                   && (!cfg_execctrl[29] || pad < 8);
    wire write_pad = levels[{1'b0, pad}] || (pad < 8 && directions[{1'b0, pad}]);
    always @(posedge clk) begin
        if (rst_n && pending) assert (coder);
        if (rst_n && write_pad) assert (in_out || in_set || in_side);
    end
endmodule
`default_nettype wire
