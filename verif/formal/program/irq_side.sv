// SPDX-License-Identifier: Apache-2.0
// Smallest collision from reset. D3Y's SM0 NOP [4] becomes NOP and both
// machines start at zero in private memories. No host, no divider gaps.
module collision #(parameter DIR = 0, CONTROL = 0) (input clk, output witness);
    reg [1:0] frame = 0;
    wire run = frame != 0;
    reg [7:0] irq = 0;
    wire [4:0] pc [0:1];
    wire [31:0] state [0:1];
    wire [7:0] raised [0:1];
    wire [1:0] writes, data;
    // Optional side 1 on pin zero. WAIT 1 IRQ 4 is the repeating control.
    localparam [15:0] HIGH = CONTROL ? 16'h38c4 : 16'hd824;
    localparam [31:0] EXEC1 = DIR ? 32'h6001f000 : 32'h4001f000;
    wire [15:0] low = pc[0] == 0 ? 16'ha042 : DIR ? 16'he080 : 16'he000;
    genvar i;
    generate for (i=0; i<2; i=i+1) begin: sm
        wire [31:0] pm, pv, dm, dv;
        mimic_sm #(.SM_ID(i)) dut (
            .clk(clk), .rst_n(run), .en(run), .restart(1'b0), .clkdiv_restart(1'b0),
            .cfg_clkdiv(32'h10000), .cfg_execctrl(i ? EXEC1 : 32'h1f000),
            .cfg_shiftctrl(32'hc0000), .cfg_pinctrl(i ? 32'h40000000 : 32'h04000000),
            .cfg_extctrl(32'b0), .cfg_wdt_limit(24'b0),
            .force_valid(1'b0), .force_instr(16'b0), .mem_instr(i ? HIGH : low),
            .pins(32'b0), .pads_now(16'b0), .irq(irq), .tx_level(4'b0), .rx_level(4'b0),
            .tx_data(32'b0), .tx_empty(1'b1), .rx_full(1'b0), .pad_oe(8'b0),
            .cod_nrzi(1'b0), .cod_stuff(3'b0), .cod_idle(1'b0), .cod_manch(1'b0),
            .cod_lvl(1'b0), .mrx_valid(1'b0), .mrx_bit(1'b0),
            .crc_send(1'b0), .crc_send_bit(1'b0), .pages_en(1'b0),
            .pc_o(pc[i]), .dbg_state(state[i]), .irq_set(raised[i]),
            .pins_mask(pm), .pins_val(pv), .dirs_mask(dm), .dirs_val(dv)
        );
        assign writes[i] = DIR ? dm[0] : pm[0];
        assign data[i] = DIR ? dv[0] : pv[0];
    end endgenerate

    // For these two ticks both instructions remain stalled. SM0's
    // second instruction is a single SET to zero on the chosen plane.
    reg waiting = 0;
    wire new_waiting, stall;
    wire [31:0] level_mask, levels, dir_mask, directions;
    wire [7:0] raise_irq;
    pio_step spec (
        .id(2'd1), .clkdiv(32'h10000), .execctrl(EXEC1),
        .shiftctrl(32'hc0000), .pinctrl(32'h40000000),
        .enabled(run), .restart(1'b0), .restart_div(1'b0),
        .inject(1'b0), .injected(16'b0), .fetched(HIGH),
        .pins(32'b0), .tx_word(32'b0), .tx_level(4'b0), .rx_level(4'b0),
        .irq(irq), .other_sets(8'b0), .other_clears(8'b0),
        .x(32'b0), .y(32'b0), .isr(32'b0), .osr(32'b0), .ni(6'b0), .no(6'd32),
        .pc(5'b0), .delay(5'b0), .waiting(waiting), .pending(1'b0),
        .forced(1'b0), .latch(16'b0), .remaining(16'b0), .fraction(8'b0),
        .new_waiting(new_waiting), .stall(stall), .raise_irq(raise_irq),
        .level_mask(level_mask), .levels(levels), .dir_mask(dir_mask), .directions(directions)
    );
    wire spec_write = DIR ? dir_mask[0] : level_mask[0];
    wire spec_bit = DIR ? directions[0] : levels[0];
    reg first = 0;
    always @(posedge clk) begin
        frame <= frame + 1'b1;
        if (run) begin
            irq <= irq | raised[1];
            waiting <= new_waiting;
            first <= frame == 1 && stall && !waiting && writes == 2'b10 &&
                     data[1] && spec_write && spec_bit && raised[1] == raise_irq;
        end
    end
    // On the collision clock SM0 writes, so no old latch value is needed.
    wire rtl_next = writes[1] ? data[1] : data[0];
    wire spec_next = spec_write ? spec_bit : data[0];
    assign witness = frame == 2 && first && pc[0] == 1 && pc[1] == 0 &&
                     stall && waiting == !CONTROL && state[1][26] == waiting &&
                     irq == (CONTROL ? 0 : 16) && !raised[1] && !raise_irq &&
                     writes == 2'b11 && !data[0] && rtl_next &&
                     spec_write == CONTROL && spec_next == CONTROL;
endmodule

module irq_side #(parameter DIR = 0) (input clk);
    wire differs, agrees;
    collision #(.DIR(DIR)) irq_wait(clk, differs);
    collision #(.DIR(DIR), .CONTROL(1)) ordinary_wait(clk, agrees);
    always @* cover (differs && agrees);
endmodule
