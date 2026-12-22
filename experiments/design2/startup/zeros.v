`default_nettype none
// Word zero is loaded by the cold-start driver. No assumption about
// other instruction words, external pins or when the store takes data.
module zeros(input clk, enable, take, input [15:0] elsewhere,
             input [31:0] pins, input [7:0] flags);
    `include "mimic_regs.vh"
    `include "cold-words.vh"
    reg live = 0, stalled = 0;
    wire push, full, empty;
    wire [31:0] data, head, pin_write, dir_write;
    wire [3:0] level;
    wire [4:0] pc;

    mimic_sm #(.SM_ID(0), .MRX(1)) machine(
        .clk(clk), .rst_n(live), .en(enable), .restart(1'b0), .clkdiv_restart(1'b0),
        .pad_oe(8'd0), .cod_nrzi(1'b0), .cod_stuff(3'd0), .cod_idle(1'b0),
        .cod_manch(1'b0), .cod_lvl(1'b0), .mrx_valid(1'b0), .mrx_bit(1'b0),
        .force_valid(1'b0), .force_instr(16'd0), .pc_o(pc),
        .cfg_clkdiv(CLKDIV_RESET), .cfg_execctrl(WRAP), .cfg_shiftctrl(SHIFTCTRL_RESET),
        .cfg_pinctrl(PINCTRL_RESET), .cfg_extctrl(EXTCTRL_RESET), .cfg_wdt_limit(24'd0),
        .mem_instr(pc == 0 ? PROGRAM[15:0] : elsewhere), .pins(pins), .irq(flags),
        .tx_empty(1'b1), .tx_data(32'd0), .tx_level(4'd0),
        .rx_full(full), .rx_level(level), .rx_push(push), .rx_data(data),
        .pins_mask(pin_write), .dirs_mask(dir_write),
        .crc_send(1'b0), .crc_send_bit(1'b0), .pages_en(1'b0));

`ifdef WRONG_BIT
    wire [31:0] word = data | 1;
`else
    wire [31:0] word = data;
`endif
    mimic_fifo queue(
        .clk(clk), .rst_n(live), .flush(1'b0), .join_tx(1'b0), .join_rx(1'b0),
        .tx_push(1'b0), .tx_wdata(32'd0), .tx_pop(1'b0), .rx_push(push),
        .rx_wdata(word), .rx_pop(take), .rx_rdata(head),
        .rx_level(level), .rx_empty(empty), .rx_full(full));

    always @(posedge clk) begin
        live <= 1;
        if (live) begin
            assert(pc == 0 && !pin_write && !dir_write);
            assert(push == (enable && !full));
            if (push) assert(data == 0);
            if (!empty) assert(head == 0);
            if (enable && full) stalled <= 1;
            cover(stalled && take && push && !empty);
        end
    end
endmodule
