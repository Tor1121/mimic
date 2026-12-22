// SPDX-License-Identifier: Apache-2.0
// A compositional induction for two PIO machines after a successful load.
// A key at this interface has already crossed the input synchronizer.
// The two writer modules are the actual parameterized machine RTL.
module service(input wire clk, input wire [3:0] phase, input wire rearm,
               input wire [26:0] upper,
               input wire [3:0] key, prior, dispatch,
               input wire [59:0] replies);
    reg second = 0;
    always @(posedge clk) second <= 1;
    always @* begin
        assume(phase <= 10);
        if (phase <= 2) assume(key != 0);
        assume(prior != 0);
        assume(dispatch != 0);
    end

    wire [15:0] words [0:31];
    assign words[0] = 16'ha00b;
`ifdef WRONG_PAGE
    assign words[1] = 16'hbc03;
`else
    assign words[1] = 16'hb803;
`endif
    genvar g;
    generate for(g=1;g<=15;g=g+1) begin: rom
        assign words[2*g] = {12'he00,replies[4*g-4+:4]};
        assign words[2*g+1] = 16'ha0a0;
    end endgenerate

    wire [4:0] pc [0:1];
    wire [31:0] mask [0:1], level [0:1], dirs [0:1];
    wire [1:0] clean, traffic;
    wire [4:0] page [0:1], number [0:1];
    wire [31:0] role [0:1], isr [0:1];
    wire [5:0] count_in [0:1];
    // While dispatching: bit 0 low gives a key, or hold exactly 1
    // on the five wires to retire both machines on successive clocks.
    wire arm = phase==6 || phase==7 || (phase>=3 && rearm);
    wire [4:0] select = arm ? 1 : {key,1'b0};
    wire [4:0] action = {prior,1'b0};
    wire [4:0] query = {dispatch,1'b1};
    wire [4:0] next_query = {prior,1'b1};
    wire [3:0] answer = replies >> ((prior-1)*4);
    wire set2 = phase==2 || phase==4;
    wire set3 = phase==5;
    wire start2 = phase==0 || phase==10;
    wire start3 = phase==3;
    wire back2 = phase==6 || phase==9;
    wire back3 = phase==7 || phase==8;
    wire [4:0] where2 = back2 ? 1 : phase==8 ? 2 : start2 ? 0 : set2 ? action : query;
    wire [4:0] where3 = back3 ? 1 : phase==9 ? 2 : phase<=3 ? 0 : set3 ? action : query;
    wire [4:0] after2 = back2 || phase==8 ? 2 : start2 ? 3 : set2 ? next_query : select;
    wire [4:0] after3 = back3 || phase==9 ? 2 : phase<3 ? 0 : start3 ? 3 : set3 ? next_query : select;

    generate for(g=0;g<2;g=g+1) begin: machine
        wire [31:0] debug;
        wire [15:0] count;
        wire [7:0] frac, irq_set, irq_clr;
        wire flip, held, push, pop, stall;
        wire enabled = (g==0) ? phase!=8 : phase>=3 && phase!=9;
        wire [4:0] addr = pc[g];
        wire [15:0] opcode = words[addr];
`ifdef WRONG_DATA
        wire [15:0] fetch = opcode ^ {15'b0,addr==12};
`else
        wire [15:0] fetch = opcode;
`endif
`ifdef WRONG_KEY
        wire [31:0] pins = {upper,select[3:1],select[4],select[0]};
`else
        wire [31:0] pins = {upper,select};
`endif
        assign count_in[g] = debug[5:0];
        // Keep these literals equal to the upload. The driver checks each.
        wire [31:0] pinctrl = (g==0) ? 32'h70106d88 : 32'h70106d89;
        assign clean[g] = (debug[27:25]==0 && debug[20:16]==0 && count==0 &&
                           frac==0 && !flip && !held);
        assign traffic[g] = push || pop || stall || (|irq_set) || (|irq_clr);
`define PORTS \
            .clk(clk), .rst_n(1'b1), .en(enabled), .restart(1'b0), .clkdiv_restart(1'b0), \
            .cod_nrzi(1'b0), .cod_stuff(3'd0), .cod_idle(1'b0), .cod_manch(1'b0), .cod_lvl(1'b0), \
            .mrx_valid(1'b0), .mrx_bit(1'b0), .force_valid(1'b0), .force_instr(16'd0), \
            .cfg_clkdiv(32'h00010000), .cfg_execctrl(32'h4e000180), .cfg_shiftctrl(32'h00080000), \
            .cfg_pinctrl(pinctrl), .cfg_extctrl(32'h20000000), .cfg_wdt_limit(24'b0), \
            .pc_o(pc[g]), .mem_instr(fetch), .pins(pins), .pad_oe(8'b0), .irq(8'b0), \
            .rx_full(1'b0), .rx_level(4'b0), .tx_empty(1'b1), .tx_data(32'b0), .tx_level(4'b0), \
            .tx_pop(pop), .rx_push(push), .pins_mask(mask[g]), .pins_val(level[g]), .dirs_mask(dirs[g]), \
            .crc_send(1'b0), .crc_send_bit(1'b0), .pages_en(1'b1), .page_mask(page[g]), \
            .irq_set(irq_set), .irq_clr(irq_clr), .dbg_state(debug), .div_cnt(count), .div_frac(frac), \
            .page_val(number[g]), .dbg_x(role[g]), .dbg_isr(isr[g]), \
            .cod_tx_flip(flip), .held_valid(held), .stall(stall)
`ifdef DIRECT
`define MODE .direct_instr(16'b0), .pio_options(3'b0)
`else
`define MODE .pio_options(2'b0)
`endif
        if(g==0) begin: left
            machine2 dut (`MODE, `PORTS);
        end else begin: right
            machine3 dut (`MODE, `PORTS);
        end
`undef MODE
`undef PORTS
    end endgenerate

    reg [4:0] expect2, expect3;
    wire [139:0] kept = {role[0],role[1],isr[0],isr[1],count_in[0],count_in[1]};
    reg [139:0] old;
    always @(posedge clk) begin
        old <= kept;
        expect2 <= after2;
        expect3 <= after3;
    end

    always @* if (!second) begin
        assume(&clean);
        assume(pc[0]==where2);
        assume(pc[1]==where3);
        assert(!(|traffic));
        assert({dirs[0],dirs[1]}==0);
        assert(page[0]==(back2 ? 3 : 0) && number[0]==(back2 ? 2 : 0));
        assert(page[1]==(back3 ? 3 : 0) && number[1]==(back3 ? 2 : 0));
        assert(mask[0]==(back2 ? 32'h18000100 : set2 ? 32'hf000 : start2 ? 32'h100 : 0));
        assert(mask[1]==(back3 ? 32'h18000200 : set3 ? 32'hf000 : start3 ? 32'h200 : 0));
        if (back2) assert(!level[0][8]);
        if (back3) assert(!level[1][9]);
        if (start2) assert(level[0][8]);
        if (start3) assert(level[1][9]);
        if (set2) assert(level[0][15:12]==answer);
        if (set3) assert(level[1][15:12]==answer);
    end else begin
        assert(&clean);
        assert(kept==old);
        assert(pc[0]==expect2);
        assert(pc[1]==expect3);
    end
endmodule
