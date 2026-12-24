// SPDX-License-Identifier: Apache-2.0
// Local induction over a real SM3 recorder step or SM2 playback step.
// No assumptions about the value of any pin or sampled data bit.
module trace_step(input wire clk, full, empty, five, slow, playing, enabled,
                  input wire [4:0] slot, input wire [31:0] pins, input wire [4:0] sample);
    reg second = 0;
    reg old_five, old_slow;
    wire wide = second ? old_five : five;
    wire divided = second ? old_slow : slow;
    reg [4:0] expect_pc;
    wire [4:0] pc, page, number;
    wire [31:0] mask, level, dirs, status, x, y, isr, osr, data;
    wire [7:0] irq_set, irq_clr, frac;
    wire [15:0] count;
    wire stall, flip, held, push, pop;
    reg [15:0] image [0:31];

`ifdef CAPTURE
    initial $readmemh("record.hex",image);
    wire [15:0] insn = (pc==7 && !wide) ? 16'h5004 : image[pc];
    wire [31:0] prefix = wide ? 32'h00000700 : 32'h00000e01;
    wire [31:0] tx = pc==2 ? 32'h0000f000 : prefix;
    wire run = 1;
    wire [31:0] divider = 32'h00010000, control = 32'h4000b000;
    wire [31:0] shift = wide ? 32'h00590000 : 32'h00490000;
    wire [31:0] mapping = 32'h4005a400, extended = 32'h00000000;
`else
    initial $readmemh("select.hex",image);
    wire [4:0] value = wide ? sample : {1'b1,sample[3:0]};
    wire [15:0] insn = !playing ? image[pc] : pc==31 ? `EXIT : {11'h700,value};
    wire [31:0] tx = 0;
    wire run = enabled;
    wire [31:0] divider = divided ? 32'h00030000 : 32'h00010000;
    wire [31:0] control = 32'h4001f000, shift = 32'h000c0000;
    wire [31:0] mapping = 32'hb415ec08, extended = 32'h20000000;
`endif

    machine dut (
        .clk(clk), .rst_n(1'b1), .en(run), .restart(1'b0), .clkdiv_restart(1'b0),
        .cod_nrzi(1'b0), .cod_stuff(3'd0), .cod_idle(1'b0), .cod_manch(1'b0), .cod_lvl(1'b0),
        .mrx_valid(1'b0), .mrx_bit(1'b0), .force_valid(1'b0), .force_instr(16'd0),
`ifdef DIRECT
        .direct_instr(16'b0), .pio_options(3'b0),
`else
        .pio_options(2'b0),
`endif
        .cfg_clkdiv(divider), .cfg_execctrl(control), .cfg_shiftctrl(shift),
        .cfg_pinctrl(mapping), .cfg_extctrl(extended), .cfg_wdt_limit(24'b0),
        .pc_o(pc), .mem_instr(insn), .pins(pins), .pad_oe(8'b0), .irq(8'b0),
        .rx_full(full), .rx_level(full ? 4'd4 : 4'd0), .tx_empty(empty), .tx_data(tx),
        .tx_level(empty ? 4'd0 : 4'd1), .tx_pop(pop), .rx_push(push), .rx_data(data),
        .pins_mask(mask), .pins_val(level), .dirs_mask(dirs),
        .crc_send(1'b0), .crc_send_bit(1'b0), .pages_en(extended[29]),
        .page_mask(page), .page_val(number),
        .irq_set(irq_set), .irq_clr(irq_clr), .dbg_state(status), .div_cnt(count), .div_frac(frac),
        .cod_tx_flip(flip), .held_valid(held), .stall(stall),
        .dbg_x(x), .dbg_y(y), .dbg_isr(isr), .dbg_osr(osr)
    );
    wire quiet = status[27:25]==0 && status[20:16]==0 && frac==0 && !flip && !held;
    always @(posedge clk) begin
        second <= 1;
        old_five <= five;
        old_slow <= slow;
    end

`ifdef CAPTURE
    wire valid = quiet && pc<=11 && count==0 &&
                 (pc!=1 || osr==prefix) && (pc<2 || x==prefix) &&
                 (pc<3 || osr==32'hf000) &&
                 (!(pc>=6 && pc<=8) || y<=30) &&
                 (!(pc>=9) || y==32'hffffffff) &&
                 (pc!=7 || (isr==prefix && status[5:0]==0)) &&
                 (pc!=10 || (isr==32'hf000 && status[5:0]==0));
    wire blocked = ((pc==0 || pc==2) && empty) ||
                   (pc==3 && pins[6]) || (pc==4 && !pins[6]) ||
                   ((pc==7 || pc==10) && full);
    wire [31:0] want = pc==10 ? 32'hf000 :
                       wide ? {27'h700,pins[15:11]} : {28'he01,pins[14:11]};
    reg [31:0] expect_y;
    always @(posedge clk) begin
        expect_y <= pc==5 ? 30 : pc==8 ? y-1 : y;
        if (blocked) expect_pc <= pc;
        else case (pc)
            8:  expect_pc <= y==0 ? 9 : 6;
            11: expect_pc <= 3;
            default: expect_pc <= pc+1;
        endcase
    end
    always @* if (!second) begin
        assume(valid);
        assume(slot==pc);
        assert(stall==blocked);
        assert(pop==((slot==0 || slot==2) && !empty));
        assert(push==((slot==7 || slot==10) && !full));
        assert(!push || data==want);
        assert(!push || (data[31:5]==27'h700 || data==32'hf000));
        assert({page,number,irq_set,irq_clr,dirs}==0);
        assert(mask==((slot==6 || slot==7) ? 32'h200 : 32'b0));
        assert(level==(slot==6 ? 32'h200 : 32'b0));
    end else begin
        assert(pc==expect_pc);
        assert(y==expect_y);
        assert(valid);
    end
`else
    wire valid = quiet && count <= (divided ? 2 : 0);
    wire issue = enabled && count==0;
    wire blocked = issue && !playing && ((pc==1 && pins[7]) || (pc==2 && !pins[7]));
    reg [15:0] expect_count;
    always @(posedge clk) begin
        expect_count <= count==0 ? (slow ? 2 : 0) : count-1;
        if (!issue || blocked) expect_pc <= pc;
        else if (!playing && pc==3) expect_pc <= pins[15:11];
        else if (!playing && pc>=4 && pc<=16) expect_pc <= 0;
        else expect_pc <= pc+1;
    end
    always @* if (!second) begin
        assume(valid);
        assume(slot==pc);
        assert(stall==blocked);
        assert({push,pop,irq_set,irq_clr,dirs}==0);
        if (!issue) begin
            assert({mask,level,page,number}==0);
        end else if (playing && pc<31) begin
            assert({page,number}==0 && mask==31 && level==value);
        end else if (playing) begin
            assert(page==15 && number==0 && mask==32'h7800001f && level==0);
        end else if (pc>=17) begin
            assert(page==15 && number==pc-16);
            assert(mask==32'h78000100 && level=={1'b0,pc[3:0],27'd0});
        end else begin
            assert({page,number}==0);
            assert(mask==(pc==0 ? 32'h100 : 0) && level==mask);
        end
    end else begin
        assert(valid);
        assert(pc==expect_pc);
        assert(count==expect_count);
    end
`endif
endmodule
