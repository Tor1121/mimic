`default_nettype none
// While the launch flag is clear the host can queue the bit count at
// any time. The other flags, pin levels and later queue entries are free.
module park(input clk, input offer, input [31:0] data, input [7:0] flags,
            input [31:0] pins, input [3:0] occupancy);
    `include "image.vh"
    reg run = 0, loaded = 0, pending = 0;
    reg [1:0] age = 0;
    reg [31:0] count;
    wire [7:0] irq = flags & ~8'h10;
    wire [31:0] inputs = {pins[31:24], irq, pins[15:0]};
    wire [31:0] osr, state, pm, dm;
    wire [4:0] pc;
    wire [15:0] divider;
    wire [7:0] flags_set, flags_clear;
    wire pop;
    wire empty = loaded ? occupancy == 0 : !pending;
`ifdef NO_PULL
    wire [31:0] shift = TX_SHIFTCTRL & ~32'h20000;
`else
    wire [31:0] shift = TX_SHIFTCTRL;
`endif
    mimic_sm tx(
        .clk(clk), .div_cnt(divider), .rst_n(run), .en(run), .restart(1'b0), .clkdiv_restart(1'b0),
        .pad_oe(8'd0), .cod_nrzi(1'b0), .cod_stuff(3'd0), .cod_idle(1'b0),
        .cod_manch(1'b1), .cod_lvl(1'b0), .mrx_valid(1'b0), .mrx_bit(1'b0),
        .force_valid(1'b0), .force_instr(16'd0), .pc_o(pc),
        .cfg_clkdiv(TX_CLKDIV), .cfg_execctrl(TX_EXECCTRL), .cfg_shiftctrl(shift),
        .cfg_pinctrl(TX_PINCTRL), .cfg_extctrl(TX_EXTCTRL), .cfg_wdt_limit(TX_WDT_LIMIT),
        .mem_instr(TX_ROM[16*pc +: 16]), .pins(inputs), .irq(irq),
        .tx_empty(empty), .tx_data(pending ? count : data), .tx_level(occupancy), .tx_pop(pop),
        .rx_full(1'b0), .rx_level(4'd0), .irq_set(flags_set), .irq_clr(flags_clear),
        .crc_send(1'b0), .crc_send_bit(1'b0), .pages_en(1'b0),
        .dbg_state(state), .dbg_osr(osr), .pins_mask(pm), .dirs_mask(dm)
    );
    always @(posedge clk) begin
        run <= 1;
        if (run) begin
            assert(pc == 0 && !flags_set && !flags_clear && !pm && !dm);
            assert(state[13:8] == (loaded ? 0 : 32));
            assert(state[27:25] == 0 && state[20:16] == 0 && divider <= 2);
            if (!loaded && !pending) assert(age == 0);
            if (pending) assert(age + divider <= 2);
            if (pop) assert(!loaded && pending);
            if (loaded) assert(!pending && osr == count);
            if (!loaded && !pending && offer) begin
                pending <= 1;
                count <= data;
            end
            if (pending && !pop) begin
                assert(age < 2);
                age <= age + 1;
            end
            if (pop) begin
                pending <= 0;
                loaded <= 1;
            end
            cover(age == 2 && pop);
        end
    end
endmodule
