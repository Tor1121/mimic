`default_nettype none
// Compare one arbitrary machine clock with the transition rules
// used to count all the possible pauses of the controller.
module burst(input wire clk, input wire [2:0] pads, input wire [31:0] data,
             input wire [3:0] tx, rx, input wire [7:0] enabled);
    `include "program.vh"
    wire [4:0] pc;
    wire [31:0] x, y, osr, isr, flags, pins, mask, directions, write_dirs, received;
    wire [23:0] wait_count;
    wire [15:0] div_count;
    wire flip, take, save, timed_out, tx_error, rx_error;
    wire [15:0] word = ROM[16*pc +: 16];
    `ifdef WRONG
        wire [15:0] instruction = pc == 4 ? 16'ha007 : word;  // send the low bit
    `else
        wire [15:0] instruction = word;
    `endif
    `ifdef NOHOLD
        wire [31:0] cfg = SHIFTCTRL ^ 32'h20000;   // turn off automatic refills
    `else
        wire [31:0] cfg = SHIFTCTRL;
    `endif
    mimic_sm device(
        .clk(clk), .rst_n(1'b1), .en(1'b1), .restart(1'b0), .clkdiv_restart(1'b0),
        .pad_oe(enabled), .cod_nrzi(1'b0), .cod_stuff(3'd0), .cod_idle(1'b0),
        .cod_manch(1'b0), .cod_lvl(1'b0), .mrx_valid(1'b0), .mrx_bit(1'b0),
        .force_valid(1'b0), .force_instr(16'd0), .cfg_clkdiv(CLKDIV),
        .cfg_execctrl(EXECCTRL), .cfg_shiftctrl(cfg), .cfg_pinctrl(PINCTRL),
        .cfg_extctrl(EXTCTRL), .cfg_wdt_limit(WDT_LIMIT),
        .pc_o(pc), .mem_instr(instruction), .pins({29'd0,pads}), .irq(8'd0),
        .tx_empty(tx == 0), .tx_data(data), .tx_level(tx), .tx_pop(take),
        .rx_full(rx == 4), .rx_level(rx), .rx_push(save), .rx_data(received),
        .txstall(tx_error), .rxstall(rx_error), .wdt_fire(timed_out),
        .pins_val(pins), .pins_mask(mask), .dirs_mask(write_dirs), .dirs_val(directions),
        .crc_send(1'b0), .crc_send_bit(1'b0), .pages_en(1'b0),
        .dbg_x(x), .dbg_y(y), .dbg_osr(osr), .dbg_isr(isr), .dbg_state(flags),
        .div_cnt(div_count), .wdt_cnt(wait_count), .cod_tx_flip(flip)
    );

    wire mosi = pads[0], sck = pads[1], cs = pads[2];
    wire [5:0] ic = flags[5:0], oc = flags[13:8];
    wire different = x != y;
    wire available = oc < 32;
    function [5:0] inc(input [5:0] value);
        inc = value == 32 ? 32 : value + 1;
    endfunction
    reg [31:0] nx, ny, ni, no;
    reg [4:0] npc;
    reg [5:0] noc, nic;
    reg [23:0] next_wait;
    reg oe, release_pin, drive, wait_here, pop, push, timeout;
    always @* begin
        nx = x;
        ny = y;
        ni = isr;
        no = osr;
        npc = pc;
        noc = oc;
        nic = ic;
        oe = 0;
        release_pin = 0;
        drive = 0;
        wait_here = 0;
        pop = 0;
        push = 0;
        case (pc)
            `include "steps.vh"
        endcase
        if (noc == 32 && tx != 0) begin
            pop = 1;
            no = data;
            noc = 0;
        end
        timeout = wait_here && wait_count == 16;
        next_wait = wait_here && !timeout ? wait_count + 1 : 0;
        if (timeout) npc = 16;
    end

    reg after = 0;
    always @(posedge clk) begin
        after <= 1;
        if (!after) begin
            assume(pc <= 26 && tx <= 4 && rx <= 4);
            assume(flags[27:16] == 0 && !flip && div_count == 0);
            assume(ic <= 32 && oc <= 32 && wait_count <= 16);
            // The pause search checks all four of these conditions.
            assume(pc != 7 || ic < 32);
            assume(pc != 8 || oc < 32);
            assume(pc != 25 || rx < 4);
            assume(oc < 32 || tx == 0);
            assert(!tx_error && !rx_error);
            assert(take == pop && save == push && timed_out == timeout);
            if (push) assert(received == isr);
            assert(mask == (drive ? 8 : 0));
            if (drive) assert(pins == (osr[31] ? 8 : 0));
            assert(write_dirs == (oe || release_pin ? 8 : 0));
            if (oe || release_pin) assert(directions == (oe ? 8 : 0));
        end else begin
            assert(flags[27:16] == 0 && !flip && div_count == 0);
            assert(pc == $past(npc) && wait_count == $past(next_wait));
            assert(x == $past(nx) && y == $past(ny));
            assert(isr == $past(ni) && osr == $past(no));
            assert(ic == $past(nic) && oc == $past(noc));
        end
    end
endmodule
