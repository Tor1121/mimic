// SPDX-License-Identifier: Apache-2.0
// Host writes only. The hierarchical probes observe settled RTL, after a
// rising edge and before the next one. The Python checker supplies the oracle.
`timescale 1ns/1ps
module payload #(parameter LATCH = 1);
    reg clk = 0, rst_n = 0, we = 0;
    reg [6:0] address = 0;
    reg [31:0] data = 0;
    always #5 clk = ~clk;
    mimic_core #(.LATCH(LATCH)) chip(.clk(clk), .rst_n(rst_n),
        .h_addr(address), .h_wdata(data), .h_we(we), .h_re(1'b0), .pads_in(16'b0));

    task write(input [6:0] addr, input [31:0] value);
        begin
            address = addr;
            data = value;
            we = 1;
            @(negedge clk);
            we = 0;
            repeat (4) @(negedge clk);
        end
    endtask

    wire [2047:0] memory;
    wire [127:0] x;
    wire [19:0] pc;
    wire [3:0] issue, forced, taken;
    genvar g;
    generate for (g=0; g<4; g=g+1) begin : observe
        assign memory[512*g +: 512] = chip.g_sm[g].mem;
        assign pc[5*g +: 5] = chip.g_sm[g].pc;
        assign x[32*g +: 32] = chip.g_sm[g].d_x;
        assign issue[g] = chip.g_sm[g].force_v;
        assign forced[g] = chip.g_sm[g].u_sm.forced;
        assign taken[g] = forced[g] && chip.g_sm[g].u_sm.exec_valid &&
            chip.g_sm[g].cur_instr == 16'd0 && chip.g_sm[g].u_sm.evaluate &&
            !chip.g_sm[g].u_sm.stall && chip.g_sm[g].u_sm.jump &&
            chip.g_sm[g].u_sm.jump_addr == 5'd0;
    end endgenerate

    localparam [24:0] PAGES = {5'd17, 5'd22, 5'd9, 5'd0, 5'd31};
    reg [15:0] words [0:159];
    integer i, j, t, repeat_at, corrupt;
    initial begin
        if (!$value$plusargs("repeat_at=%d", repeat_at)) $fatal(1, "missing repeat_at");
        corrupt = $test$plusargs("corrupt");
        $readmemh("words.hex", words);
        repeat (2) @(negedge clk);
        rst_n = 1;
        write(7'h6b, 1);
        for (i=0; i<5; i=i+1) begin
            write(7'h1b, {PAGES[i*5 +: 5], 5'b0});
            for (j=0; j<32; j=j+1)
                write(7'h1c, words[i*32+j] ^ (corrupt && i==4 && j==23));
        end
        for (i=0; i<4; i=i+1) begin
            write(7'h0f, 1 << (8+i));                        // only this SM, PC 0
            write(7'h10, 16'he000 | PAGES[i*5 +: 5]);        // SET PINS, page
            write(7'h25 + i*16, (5 << 26) | (27 << 5));     // all five page pins
            write(7'h28 + i*16, 1 << 29);                   // EXTCTRL.PAGES
        end
        address = 0;
        data = 15;
        we = 1;
        @(negedge clk);
        we = 0;
        @(negedge clk);                                     // four SETs have executed

        for (t=0; t<=497; t=t+1) begin
            address = 7'h1d;
            data = PAGES[24:20];
            we = t == repeat_at;
            #1;                                             // allow host decode to settle
            $write("TRACE %0d %h %h %h %h %h %h %h %h %h %h ", t, we,
                   chip.u_store.fair_pages, chip.st_hold, chip.u_store.pend,
                   chip.u_store.pend_page, chip.u_store.page_pins, chip.u_store.pg_busy,
                   chip.u_store.pg_sm, chip.u_store.pg_page, chip.u_store.pg_word);
            $write("%h %h %h %h %h %h %h %h %h %h %h %h %h ", chip.u_store.pg_jump,
                   chip.u_store.m_wen, chip.u_store.m_ren, chip.u_store.m_addr,
                   chip.u_store.m_dout, chip.st_imem, chip.st_ptr, chip.st_mask,
                   chip.bus_we, chip.bus_re, chip.bus_addr, chip.bus_wdata, chip.sw_accept);
            $write("%h %h %h %h %h %h ", chip.sw_setup, chip.sw_go, chip.sw_addr,
                   chip.sw_data, chip.iw_addr, chip.iw_mask);
            $display("%h %h %h %h %h %h", issue, forced, taken, pc, x, memory);
            @(negedge clk);
        end
        $finish;
    end
endmodule
