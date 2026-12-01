// SPDX-License-Identifier: Apache-2.0
//
// mimic_fifo: the TX and RX FIFO of one state machine.
//
// Both FIFOs live in one block of 2*DEPTH words. Normally each gets DEPTH
// words. With join_tx the TX FIFO takes all of them and the RX FIFO has depth
// zero (it then reads as both empty and full); join_rx is the mirror image.
// Changing the join bits must be accompanied by `flush`.
//
//   TX: host pushes, state machine pops.     RX: state machine pushes, host pops.
//
// A push to a full FIFO and a pop from an empty one are ignored here; the
// register block turns those into the TXOVER / RXUNDER sticky flags.

`default_nettype none

module mimic_fifo #(
    parameter DEPTH_LOG2 = 2                 // DEPTH = 4 words per FIFO
) (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        flush,
    input  wire        join_tx,
    input  wire        join_rx,

    input  wire        tx_push,
    input  wire [31:0] tx_wdata,
    input  wire        tx_pop,
    output wire [31:0] tx_rdata,
    output wire        tx_empty,
    output wire        tx_full,
    output wire [3:0]  tx_level,

    input  wire        rx_push,
    input  wire [31:0] rx_wdata,
    input  wire        rx_pop,
    output wire [31:0] rx_rdata,
    output wire        rx_empty,
    output wire        rx_full,
    output wire [3:0]  rx_level
);
    localparam AW    = DEPTH_LOG2 + 1;       // address width of the shared storage
    localparam DEPTH = 1 << DEPTH_LOG2;

    reg [31:0] mem [0:2*DEPTH-1];
    reg [AW-1:0] tx_wr, tx_rd, rx_wr, rx_rd;
    reg [AW:0]   tx_cnt, rx_cnt;             // 0 .. 2*DEPTH

    wire [AW:0] tx_depth = join_rx ? {(AW+1){1'b0}} : (join_tx ? 2*DEPTH : DEPTH);
    wire [AW:0] rx_depth = join_tx ? {(AW+1){1'b0}} : (join_rx ? 2*DEPTH : DEPTH);

    // pointers wrap inside the region each FIFO owns
    wire [AW-1:0] tx_wrap = join_tx ? {AW{1'b1}} : {1'b0, {DEPTH_LOG2{1'b1}}};
    wire [AW-1:0] rx_wrap = join_rx ? {AW{1'b1}} : {1'b0, {DEPTH_LOG2{1'b1}}};
    wire [AW-1:0] rx_base = join_rx ? {AW{1'b0}} : DEPTH[AW-1:0];

    assign tx_empty = (tx_cnt == 0);
    assign tx_full  = (tx_cnt >= tx_depth);
    assign rx_empty = (rx_cnt == 0);
    assign rx_full  = (rx_cnt >= rx_depth);

    wire do_tx_push = tx_push & ~tx_full;
    wire do_tx_pop  = tx_pop  & ~tx_empty;
    wire do_rx_push = rx_push & ~rx_full;
    wire do_rx_pop  = rx_pop  & ~rx_empty;

    wire [AW-1:0] tx_waddr = tx_wr;
    wire [AW-1:0] rx_waddr = rx_base + rx_wr;
    wire [AW-1:0] rx_raddr = rx_base + rx_rd;

    assign tx_rdata = mem[tx_rd];
    assign rx_rdata = mem[rx_raddr];

    // levels are reported in 4 bits (DEPTH_LOG2 <= 2 keeps them exact)
    wire [AW+4:0] tx_cnt_w = {4'd0, tx_cnt};
    wire [AW+4:0] rx_cnt_w = {4'd0, rx_cnt};
    assign tx_level = tx_cnt_w[3:0];
    assign rx_level = rx_cnt_w[3:0];

    integer k;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            tx_wr <= 0;  tx_rd <= 0;  tx_cnt <= 0;
            rx_wr <= 0;  rx_rd <= 0;  rx_cnt <= 0;
            for (k = 0; k < 2*DEPTH; k = k + 1)
                mem[k] <= 32'd0;
        end else begin
            if (do_tx_push) begin
                mem[tx_waddr] <= tx_wdata;
                tx_wr <= (tx_wr + 1'b1) & tx_wrap;
            end
            if (do_rx_push) begin
                mem[rx_waddr] <= rx_wdata;
                rx_wr <= (rx_wr + 1'b1) & rx_wrap;
            end
            if (do_tx_pop)
                tx_rd <= (tx_rd + 1'b1) & tx_wrap;
            if (do_rx_pop)
                rx_rd <= (rx_rd + 1'b1) & rx_wrap;
            tx_cnt <= tx_cnt + {{AW{1'b0}}, do_tx_push} - {{AW{1'b0}}, do_tx_pop};
            rx_cnt <= rx_cnt + {{AW{1'b0}}, do_rx_push} - {{AW{1'b0}}, do_rx_pop};
            if (flush) begin
                tx_wr <= 0;  tx_rd <= 0;  tx_cnt <= 0;
                rx_wr <= 0;  rx_rd <= 0;  rx_cnt <= 0;
            end
        end
    end

`ifdef FORMAL
    // ------------------------------------------------------------------
    // Properties, proven for all input sequences by k-induction
    // (verif/formal, `make formal`). Not part of the synthesized design.
    //
    // Environment, as mimic_core provides it: reset first, and the join bits
    // only change in the cycle after a flush.
    reg f_reset_seen = 1'b0;
    reg f_past_valid = 1'b0;
    always @(posedge clk) begin
        f_past_valid <= 1'b1;
        if (!rst_n) f_reset_seen <= 1'b1;
        if (!f_past_valid) assume (!rst_n);
        if (f_past_valid && ($past(join_tx) != join_tx || $past(join_rx) != join_rx))
            assume ($past(flush) || !$past(rst_n));
    end
    wire f_live = f_reset_seen && rst_n;

    // one arbitrary word followed through each FIFO
    (* anyconst *) reg [31:0] f_val;
    (* anyseq *)   reg        f_pick;
    reg          f_tx_in = 1'b0, f_rx_in = 1'b0;   // the word is in the FIFO
    reg [AW:0]   f_tx_ahead, f_rx_ahead;           // entries in front of it
    always @(posedge clk) begin
        if (!rst_n || flush) begin
            f_tx_in <= 1'b0;  f_rx_in <= 1'b0;
        end else begin
            if (!f_tx_in && do_tx_push && f_pick && tx_wdata == f_val) begin
                f_tx_in <= 1'b1;
                f_tx_ahead <= tx_cnt - {{AW{1'b0}}, do_tx_pop};
            end else if (f_tx_in && do_tx_pop) begin
                if (f_tx_ahead == 0) f_tx_in <= 1'b0;
                else                 f_tx_ahead <= f_tx_ahead - 1'b1;
            end
            if (!f_rx_in && do_rx_push && f_pick && rx_wdata == f_val) begin
                f_rx_in <= 1'b1;
                f_rx_ahead <= rx_cnt - {{AW{1'b0}}, do_rx_pop};
            end else if (f_rx_in && do_rx_pop) begin
                if (f_rx_ahead == 0) f_rx_in <= 1'b0;
                else                 f_rx_ahead <= f_rx_ahead - 1'b1;
            end
        end
    end
    wire [AW-1:0] f_tx_slot = (tx_rd + f_tx_ahead[AW-1:0]) & tx_wrap;
    wire [AW-1:0] f_rx_slot = rx_base + ((rx_rd + f_rx_ahead[AW-1:0]) & rx_wrap);

    always @(posedge clk) if (f_live) begin
        // 1. a FIFO never holds more than its depth, a joined-away FIFO nothing
        assert (tx_cnt <= tx_depth);
        assert (rx_cnt <= rx_depth);
        // 2. pointers stay inside the region the FIFO owns and agree with the count
        assert ((tx_wr & ~tx_wrap) == 0 && (tx_rd & ~tx_wrap) == 0);
        assert ((rx_wr & ~rx_wrap) == 0 && (rx_rd & ~rx_wrap) == 0);
        assert (((tx_wr - tx_rd) & tx_wrap) == (tx_cnt[AW-1:0] & tx_wrap));
        assert (((rx_wr - rx_rd) & rx_wrap) == (rx_cnt[AW-1:0] & rx_wrap));
        // 3. the two FIFOs never write the same word of the shared storage
        assert (!(do_tx_push && do_rx_push && tx_waddr == rx_waddr));
        // 4. a word pushed comes out unchanged, after exactly the words that
        //    were in front of it (order and integrity, whatever the other
        //    FIFO does meanwhile)
        if (f_tx_in) begin
            assert (f_tx_ahead < tx_cnt);
            assert (mem[f_tx_slot] == f_val);
        end
        if (f_rx_in) begin
            assert (f_rx_ahead < rx_cnt);
            assert (mem[f_rx_slot] == f_val);
        end
        // 5. the flags mean what they say
        assert (tx_empty == (tx_cnt == 0));
        assert (rx_empty == (rx_cnt == 0));
    end

    // reachability: both FIFOs can fill, and a joined FIFO can hold 2*DEPTH
    always @(posedge clk) if (f_live) begin
        cover (tx_full && rx_full && !join_tx && !join_rx);
        cover (join_tx && tx_cnt == 2*DEPTH);
        cover (join_rx && rx_cnt == 2*DEPTH);
        cover (f_tx_in && f_tx_ahead == 0 && do_tx_pop);
    end
`endif
endmodule

`default_nettype wire
