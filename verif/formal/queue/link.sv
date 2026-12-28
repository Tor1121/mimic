// A combinational cut at the four FIFO ports. Unconstrained inputs include
// both the host and the store's transactions on the shared register bus.
// `h_hold` says that the SPI port has a copy of the word at h_addr, `h_got`
// that there was a word to copy. A read is on the bus with the host's address.
module link(input [6:0] other_addr,h_addr,sw_addr, input bus_we,h_re,h_hold,h_got,sw_setup,
            input [31:0] bus_wdata,sw_data, input [127:0] ext,shift,heads,
            input [3:0] rx_empty,tx_full, output [3:0] bad,
            output concurrent,blocked,clear_bus,clear_move,waits,nothing);
    localparam N_SM=4;
    `include "mimic_regs.vh"
    wire bus_re=h_re;
    wire [6:0] bus_addr=h_re ? h_addr : other_addr;
    // DECODE
    wire [3:0] put,ask,get,held,clear,move;
    for(genvar g=0;g<4;g=g+1) begin
        wire [31:0] r_extctrl=ext[g*32+:32], r_shiftctrl=shift[g*32+:32];
        wire [31:0] rx_rdata=heads[g*32+:32];
        // ROUTE
        assign put[g]=bus_we && bus_addr==38+16*g;
        assign ask[g]=bus_re && bus_addr==39+16*g;
        assign get[g]=ask[g] && h_got;                  // nothing copied, nothing removed
        assign held[g]=h_hold && h_addr==39+16*g;       // copied and not yet removed
        assign clear[g]=sw_setup && sw_addr==34+16*g &&
                        sw_data[31:30]!=shift[32*g+30+:2];
        if (g==0) assign move[g]=0;
        else assign move[g]=ext[32*g+11] && !(rx_empty[g-1] || tx_full[g] ||
                             get[g-1] || held[g-1] || put[g] || clear[g-1] || clear[g]);
        wire [31:0] expected=g==0 ? bus_wdata :
                          move[g] ? heads[32*(g-1)+:32] : bus_wdata;
        assign bad[g]=flush!=clear[g] || rx_held[g]!=held[g] || rx_miss[g]!=(ask[g] && !h_got) || link_move[g]!=move[g] ||
                      rx_head[g*32+:32]!=rx_rdata ||
                      actual_put!=(put[g] || move[g]) ||
                      actual_get!=(get[g] || move[(g+1)%4]) ||
                      (actual_put && actual_data!=expected);
    end
    wire ready=ext[43] && !rx_empty[0] && !tx_full[1];
    assign concurrent=move[1] && put[2];
    assign blocked=ready && put[1] && !move[1] && !clear;
    assign clear_bus=clear[1] && put[1];
    assign clear_move=ready && clear[0] && !move[1] && !put && !get && !held;
    assign waits=ready && held[0] && !move[1] && !put && !ask && !clear;
    assign nothing=ask[0] && !get[0] && move[1];
endmodule
