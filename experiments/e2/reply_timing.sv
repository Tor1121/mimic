// SPDX-License-Identifier: Apache-2.0
// Conditional suffix of the one-shot program, in the two actual machines.
// t=0 is the first raw SE0 sample. At pc 15 the previous JMP PIN, three
// ticks earlier, observed a non-SE0 through the two synchronizers and
// registered comparator. This JMP PIN observes SE0. The possible offsets
// of pc 15 relative to the first raw SE0 are therefore 3, 4 and 5.
`default_nettype none
module reply_timing(input wire clk);
    `include "firmware.vh"
    (* anyconst *) reg [3:0] enter, width;
    (* anyconst *) reg valid;
    (* anyseq *) reg [31:0] external;
    initial assume(3 <= enter && enter <= 5 && 7 <= width && width <= 9);

    reg [2:0] boot = 0;
    wire run = boot == 4;
    reg [5:0] t = 0;
    reg [1:0] sync0 = 2, sync1 = 2, out = 2, oe = 0;
    reg low = 0, idle = 1, flag = 0;
    wire [7:0] irq = {external[23:18], flag, external[16]};
    wire [31:0] pins = {external[31], idle, external[29], valid, external[27], low,
                        external[25:24], irq, external[15:4], sync1, external[1:0]};
    wire [31:0] pm[2:3], pv[2:3], dm[2:3], dv[2:3];
    wire [7:0] raise[2:3], clear[2:3];
    wire [4:0] pc[2:3];
    wire [31:0] x[2:3], osr[2:3];
    for (genvar i=2; i<=3; i=i+1) begin: machines
        localparam RX = i==2;
        localparam [511:0] ROM = RX ? RX_ROM : TX_ROM;
        // RX jumps to the check. TX pulls the ACK and loads X=15 while idle.
        wire [15:0] preload = RX ? 16'h000f : boot == 1 ? 16'h80a0 : 16'he02f;
        mimic_sm #(.SM_ID(i), .MRX(0), .SUPPORT_COMPAT(1)) u_sm (
            .clk(clk), .rst_n(boot!=0), .en(run && (!RX || t>=enter)),
            .restart(1'b0), .clkdiv_restart(1'b0), .pad_oe({4'd0,oe,2'd0}),
            .cod_nrzi(1'b1), .cod_stuff(3'd6), .cod_idle(1'b0), .cod_manch(1'b1),
            .cod_lvl(1'b0), .mrx_valid(1'b0), .mrx_bit(1'b0), .pio_options(4'd0),
            .force_valid(boot==1 || boot==2), .force_instr(preload),
            .cfg_clkdiv(RX ? RX_CLKDIV : TX_CLKDIV), .cfg_execctrl(RX ? RX_EXECCTRL : TX_EXECCTRL),
            .cfg_shiftctrl(RX ? RX_SHIFTCTRL : TX_SHIFTCTRL),
            .cfg_pinctrl(RX ? RX_PINCTRL : TX_PINCTRL), .cfg_extctrl(RX ? RX_EXTCTRL : TX_EXTCTRL),
            .cfg_wdt_limit(24'd0), .pc_o(pc[i]), .mem_instr(ROM[16*pc[i] +: 16]),
            .pins(pins), .irq(irq), .irq_set(raise[i]), .irq_clr(clear[i]),
            // The forced PULL queued at boot 1 executes at boot 2.
            .tx_empty(boot!=2 || RX), .tx_data(32'h569a5999), .tx_level(4'd0),
            .rx_full(1'b0), .rx_level(4'd0), .crc_send(1'b0), .crc_send_bit(1'b0),
            .pages_en(1'b0), .pins_val(pv[i]), .pins_mask(pm[i]),
            .dirs_val(dv[i]), .dirs_mask(dm[i]), .dbg_x(x[i]), .dbg_osr(osr[i])
        );
    end
    // Core output registers with the same masked write order and IRQ priority.
    wire [1:0] next_out = ((((out & ~pm[2][3:2]) | (pv[2][3:2] & pm[2][3:2])) &
                           ~pm[3][3:2]) | (pv[3][3:2] & pm[3][3:2]));
    wire [1:0] next_oe = ((((oe & ~dm[2][3:2]) | (dv[2][3:2] & dm[2][3:2])) &
                          ~dm[3][3:2]) | (dv[3][3:2] & dm[3][3:2]));
    always @(posedge clk) begin
        if (!run) boot <= boot+1;
        else begin
            t <= t+1;
            sync0 <= t<width ? 0 : 2;
            sync1 <= sync0;
            low <= sync1==0;
            idle <= sync1==2;
            flag <= (flag & ~(clear[2][1] | clear[3][1])) | raise[2][1] | raise[3][1];
            out <= next_out;
            oe <= next_oe;
        end
    end
    // RX reaches WAIT 1 GPIO 30 eight ticks after pc 15. The idle match
    // appears three ticks after returning to J. The first K follows after
    // IRQ, WAIT, two delay clocks in the repaired version, SET and OUT.
    wire [5:0] wait_done = enter+8 > width+3 ? enter+8 : width+3;
    wire [5:0] k = wait_done + 4 + GUARD;
    reg sent = 0;
    always @(posedge clk) if (run) begin
        if (t==0) begin
            assert(pc[2]==15 && pc[3]==0);
            assert(x[3]==15 && osr[3]==32'h569a5999);
        end
        if (t==enter) assert(low && !idle);
        if (!valid || t+1<k) assert(next_oe==0);
        if (valid && t+1==k) assert(next_oe==3 && next_out==2);
        if (valid && t==k) assert(next_oe==3 && next_out==1);
        if (!sent && next_oe==3 && next_out==1) begin
            sent <= 1;
            assert(valid && t==k);
            // The previous J edge can lead the first J sample by <1 clock.
            assert(t>=width+8 && t<width+26);
        end
        if (t==35) assert(sent==valid);
    end
    for (genvar a=3; a<=5; a=a+1)
        for (genvar b=7; b<=9; b=b+1)
            for (genvar c=0; c<=1; c=c+1)
                always @(posedge clk)
                    cover(run && t==35 && enter==a && width==b && valid==c && sent==c);
endmodule
`default_nettype wire
