// SPDX-License-Identifier: Apache-2.0
// One actual state machine. The generating script supplies the named SM,
// the memory image and the five words written by the loader.
module `UNIT(
    input clk, input [31:0] pins, input [3:0] tx_count, rx_count, input [31:0] tx,
    output [4:0] pc, output [31:0] x, y, isr, osr,
    output [5:0] n, output [4:0] delay, output [15:0] period,
    output [7:0] up, down, output [31:0] mask, level, data,
    output quiet, passive, pop, push, stall);
    reg [15:0] image [0:31];
    initial $readmemh(`PROGRAM,image);
    wire [7:0] fraction;
    wire [31:0] direction, status;
    wire [4:0] page;
    wire held, flip;
    `CHIP u (
        .clk(clk), .rst_n(1'b1), .en(1'b1), .restart(1'b0), .clkdiv_restart(1'b0),
        .cod_nrzi(1'b0), .cod_stuff(3'd0), .cod_idle(1'b0), .cod_manch(1'b0), .cod_lvl(1'b0),
        .mrx_valid(1'b0), .mrx_bit(1'b0), .force_valid(1'b0), .force_instr(16'd0),
`ifdef DIRECT
        .direct_instr(16'd0), .pio_options(3'd0),
`else
        .pio_options(2'd0),
`endif
        .cfg_clkdiv(`DIVIDER), .cfg_execctrl(`EXEC), .cfg_shiftctrl(`SHIFT),
        .cfg_pinctrl(`PADS), .cfg_extctrl(`EXTRA), .cfg_wdt_limit(24'd0),
        .pc_o(pc), .mem_instr(image[pc]), .pins(pins), .pad_oe(8'hf0), .irq(pins[23:16]),
        .rx_full(rx_count>=4), .rx_level(rx_count), .tx_empty(tx_count==0), .tx_data(tx),
        .tx_level(tx_count), .tx_pop(pop), .rx_push(push), .rx_data(data),
        .pins_mask(mask), .pins_val(level), .dirs_mask(direction),
        .crc_send(1'b0), .crc_send_bit(1'b0), .pages_en(1'b0), .page_mask(page),
        .irq_set(up), .irq_clr(down), .dbg_state(status),
        .div_cnt(period), .div_frac(fraction), .cod_tx_flip(flip), .held_valid(held),
        .stall(stall), .dbg_x(x), .dbg_y(y), .dbg_isr(isr), .dbg_osr(osr));
    assign quiet = {status[27:25],fraction,held,flip}==0;
    assign passive = {direction,page}==0;
    assign n = status[5:0];
    assign delay = status[20:16];
endmodule
