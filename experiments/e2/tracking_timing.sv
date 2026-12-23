// SPDX-License-Identifier: Apache-2.0
// Last WAIT in the SM2 receive loop, next to the actual SM3 page.
// The synchronized first SE0 is t=2. The last usable strobe reaches
// WAIT at t=0, 1 or 2. A fourth case deliberately misses the deadline.
`default_nettype none
module tracking_timing(input wire clk);
    `include "firmware.vh"
    (* anyconst *) reg [1:0] enter;
    (* anyconst *) reg [3:0] width;
    (* anyconst *) reg valid;
    (* anyseq *) reg [31:0] external;
    initial assume(7 <= width && width <= 9);
    reg [2:0] boot = 0;
    wire run = boot == 6;
    reg [5:0] t = 0;
    reg [1:0] out = 2, oe = 0;
    reg low = 0, idle = 1, grant = 0;
    wire [1:0] pair = t>=2 && t<2+width ? 0 : 2;
    wire [7:0] irq = {external[23], t==enter, external[21], grant, external[19:16]};
    wire [31:0] pins = {external[31], idle, external[29], valid, external[27], low,
                        external[25:24], irq, external[15:4], pair, external[1:0]};
    wire [31:0] pm[2:3], pv[2:3], dm[2:3], dv[2:3];
    wire [7:0] raise[2:3], clear[2:3];
    wire [4:0] pc[2:3];
    wire [31:0] x[2:3], y[2:3], isr[2:3], osr[2:3];
    for (genvar i=2; i<=3; i=i+1) begin: machines
        localparam RX = i==2;
        localparam [511:0] ROM = RX ? RX_ROM : TX_ROM;
        // SM2 reached WAIT after the last IN, X=0 and no pending stuff.
        // SM3 has already loaded the J and the direction/ACK word.
        wire [15:0] preload = RX ? 16'h0013 :
                              boot==2 ? 16'ha0c7 : boot==4 ? 16'he041 : 16'h80a0;
        mimic_sm #(.SM_ID(i), .MRX(0), .SUPPORT_COMPAT(1)) u_sm (
            .clk(clk), .rst_n(boot!=0), .en(run), .restart(1'b0), .clkdiv_restart(1'b0),
            .pad_oe({4'd0,oe,2'd0}), .cod_nrzi(1'b1), .cod_stuff(3'd6), .cod_idle(1'b0),
            .cod_manch(1'b1), .cod_lvl(1'b0), .mrx_valid(1'b0), .mrx_bit(1'b0),
            .pio_options(4'd0), .force_valid(boot==1 || (!RX && boot>=2 && boot<=4)),
            .force_instr(preload), .cfg_clkdiv(RX ? RX_CLKDIV : TX_CLKDIV),
            .cfg_execctrl(RX ? RX_EXECCTRL : TX_EXECCTRL),
            .cfg_shiftctrl(RX ? RX_SHIFTCTRL : TX_SHIFTCTRL),
            .cfg_pinctrl(RX ? RX_PINCTRL : TX_PINCTRL), .cfg_extctrl(RX ? RX_EXTCTRL : TX_EXTCTRL),
            .cfg_wdt_limit(24'd0), .pc_o(pc[i]), .mem_instr(ROM[16*pc[i] +: 16]),
            .pins(pins), .irq(irq), .irq_set(raise[i]), .irq_clr(clear[i]),
            .tx_empty(RX || (boot!=2 && boot!=4)), .tx_data(boot==2 ? 32'd2 : 32'h5a696667),
            .tx_level(4'd0), .rx_full(1'b0), .rx_level(4'd0), .crc_send(1'b0),
            .crc_send_bit(1'b0), .pages_en(!RX), .pins_val(pv[i]), .pins_mask(pm[i]),
            .dirs_val(dv[i]), .dirs_mask(dm[i]), .dbg_x(x[i]), .dbg_y(y[i]),
            .dbg_isr(isr[i]), .dbg_osr(osr[i])
        );
    end
    wire [1:0] next_out = ((((out & ~pm[2][3:2]) | (pv[2][3:2] & pm[2][3:2])) &
                           ~pm[3][3:2]) | (pv[3][3:2] & pm[3][3:2]));
    wire [1:0] next_oe = ((((oe & ~dm[2][3:2]) | (dv[2][3:2] & dm[2][3:2])) &
                          ~dm[3][3:2]) | (dv[3][3:2] & dm[3][3:2]));
    wire answer = valid && enter<3;
    always @(posedge clk) begin
        if (!run) boot <= boot+1;
        else begin
            t <= t+1;
            low <= pair==0;
            idle <= pair==2;
            grant <= (grant & ~(clear[2][4] | clear[3][4])) | raise[2][4] | raise[3][4];
            out <= next_out;
            oe <= next_oe;
            if (t==0) begin
                assert(pc[2]==19 && pc[3]==0 && x[2]==0);
                assert(y[3]==1 && isr[3]==2 && osr[3]==32'h5a696667);
            end
            if (t==enter) assert(clear[2][6]);
            assert(grant==(valid && t>=enter+9));
            if (t==11) assert(grant==answer);
            if (!answer || t<20) assert(next_oe==0);
            if (answer && t==20) assert(next_oe==3 && next_out==2);
            if (answer && t==21) begin
                assert(next_oe==3 && next_out==1);
                // Two flops precede this harness. The first raw J sample
                // occurs at t=width. Its edge can lead it by <1 clock.
                assert(t>=width+8 && t<width+26);
            end
            if (t==22 && !answer) assert(pc[3]==5);
        end
    end
    for (genvar a=0; a<=3; a=a+1)
        for (genvar b=7; b<=9; b=b+1)
            for (genvar c=0; c<=1; c=c+1)
                always @(posedge clk)
                    cover(run && t==22 && enter==a && width==b && valid==c &&
                          (answer ? (oe==3 && out==1) : (oe==0 && pc[3]==5)));
endmodule
`default_nettype wire
