// SPDX-License-Identifier: Apache-2.0
// One step of the actual SM2 from an arbitrary valid teaching state.
// The opcode file is decoded from the common setup in the pin records.
module author(input wire clk, full, input wire [31:0] pins,
              input wire [4:0] slot, input wire [3:0] key, reply);
    reg second = 0;
    reg [4:0] expect_pc;
    reg [3:0] sampled_key, sampled_reply;
    wire [4:0] pc, page, number;
    wire [31:0] mask, level, dirs, status, x, y, isr, osr, data;
    wire [7:0] irq_set, irq_clr, frac;
    wire [15:0] count;
    wire stall, flip, held, push, pop;

    reg [15:0] code [0:31];
    initial $readmemh("upload.hex", code);

    machine2 dut (
        .clk(clk), .rst_n(1'b1), .en(1'b1), .restart(1'b0), .clkdiv_restart(1'b0),
        .cod_nrzi(1'b0), .cod_stuff(3'd0), .cod_idle(1'b0), .cod_manch(1'b0), .cod_lvl(1'b0),
        .mrx_valid(1'b0), .mrx_bit(1'b0), .force_valid(1'b0), .force_instr(16'd0),
`ifdef DIRECT
        .direct_instr(16'b0), .pio_options(3'b0),
`else
        .pio_options(2'b0),
`endif
        .cfg_clkdiv(32'h00010000), .cfg_execctrl(32'h4e000180), .cfg_shiftctrl(32'h00080000),
        .cfg_pinctrl(32'h70106d88), .cfg_extctrl(32'h20000000), .cfg_wdt_limit(24'b0),
        .pc_o(pc), .mem_instr(code[pc]), .pins(pins), .pad_oe(8'b0), .irq(8'b0),
        .rx_full(full), .rx_level(full ? 4'd4 : 4'd0), .tx_empty(1'b1), .tx_data(32'b0),
        .tx_level(4'b0), .tx_pop(pop), .rx_push(push), .rx_data(data),
        .pins_mask(mask), .pins_val(level), .dirs_mask(dirs),
        .crc_send(1'b0), .crc_send_bit(1'b0), .pages_en(1'b1), .page_mask(page), .page_val(number),
        .irq_set(irq_set), .irq_clr(irq_clr), .dbg_state(status), .div_cnt(count), .div_frac(frac),
        .cod_tx_flip(flip), .held_valid(held), .stall(stall),
        .dbg_x(x), .dbg_y(y), .dbg_isr(isr), .dbg_osr(osr)
    );

    // Fold the assembled command back to its exact prefix at each slot.
    // The high five bits are always zero. The select bit is always one.
    wire [3:0] k = second ? sampled_key : key;
    wire [3:0] v = second ? sampled_reply : reply;
    wire [31:0] command = {5'd0,1'b1,5'd0,k,1'b0,12'he00,v};
    reg [5:0] bits;
    always @* begin
        case (pc)
            14: bits = 1;
            15: bits = 6;
            16: bits = 10;
            17, 18: bits = 11;
            19: bits = 16;
            20: bits = 23;
            21: bits = 27;
            default: bits = 0;
        endcase
    end
    wire clean = status[27:25]==0 && status[20:16]==0 && count==0 && frac==0 && !flip && !held;
    wire valid = clean && isr==(command >> (27-bits)) && status[5:0]==bits &&
                 (pc!=0 || x==0) && (pc!=10 || osr[7:0]=={v,k}) &&
                 (!(pc>=11 && pc<=20) || osr[3:0]==v) &&
                 (!(pc>=11 && pc<=15) || y==k) &&
                 (!(pc>=12 && pc<=21) || k!=0) &&
                 (pc!=13 || x==1) && (pc!=18 || x==28) && (pc!=25 || x==0);

    wire blocked = (pc==7 && !pins[15]) || (pc==21 && full) || (pc==22 && pins[15]);
    always @(posedge clk) begin
        second <= 1;
        sampled_key <= pc==9 ? pins[3:0] : key;
        sampled_reply <= pc==9 ? pins[7:4] : reply;
        if (blocked)
            expect_pc <= pc;
        else case (pc)
            0, 23: expect_pc <= 7;
            8: expect_pc <= pins[14] ? 24 : 9;
            11: expect_pc <= key==0 ? 22 : 12;
            default: expect_pc <= pc+1;
        endcase
    end

    always @* if (!second) begin
        assume(slot==0 || (slot>=7 && slot<=25));
        assume(pc==slot);
        assume(valid);
        assert(stall==blocked);
        assert(push==(slot==21 && !full));
        if (push) begin
            assert(data==command);
            assert(data[25:16]>=2 && data[25:16]<=30 && !data[16]);
            assert(data[15:4]==12'he00);
        end
        assert(!pop && {irq_set,irq_clr,dirs}==0);
        assert(page==(slot==25 ? 5'd3 : 5'd0) && number==0);
        assert(mask==(slot==25 ? 32'h18000100 : 32'd0) && (mask & level)==0);
    end else begin
        assert(pc==expect_pc);
        assert(valid);
    end
endmodule
