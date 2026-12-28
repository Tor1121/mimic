    // Glue only. Reference state has no knowledge of banks or pointers.
    // The first freely chosen edge since clear marks a transaction.
    // Neither the choice nor the universal value constrains DUT inputs.
    reg chosen;
    always @(posedge clk) chosen <= rst_n && !flush && (chosen || f_pick);
    wire mark = !chosen && f_pick;
    wire [31:0] tag = f_val;
    wire [255:0] tlist, rlist;
    wire [3:0] nt, nr;
    wire te, tf, re, rf;
    queue_ref t(clk, !rst_n || flush, join_tx, join_rx, tx_push, tx_pop,
                {31'b0,mark && tx_wdata == tag}, nt, te, tf, tlist);
    queue_ref r(clk, !rst_n || flush, join_rx, join_tx, rx_push, rx_pop,
                {31'b0,mark && rx_wdata == tag}, nr, re, rf, rlist);

    always @(posedge clk) if (f_live) begin
        if (!chosen) assert (!f_tx_in && !f_rx_in);
        assert ({tx_level,tx_empty,tx_full} == {nt,te,tf});
        assert ({rx_level,rx_empty,rx_full} == {nr,re,rf});
        if (!te && tlist[0]) assert (tx_rdata == tag);
        if (!re && rlist[0]) assert (rx_rdata == tag);
        cover (tlist[0] && !te && tx_pop && !flush);
        cover (rlist[0] && !re && rx_pop && !flush);
        cover (tx_rd == 7 && do_tx_pop && !flush);
        cover (rx_rd == 7 && do_rx_pop && !flush);
        cover (do_tx_pop && do_tx_push && do_rx_push && do_rx_pop && !flush);
        cover (tx_full && tx_push && do_tx_pop && !flush);
        cover (rx_empty && rx_pop && do_rx_push && !flush);
        cover (join_tx && join_rx && tf && rf && te && re);
        cover (flush && do_tx_push && do_rx_push);
    end

    // Relate independent ranks to the existing tracked-word invariant.
    for (genvar j=0; j<8; j=j+1) begin : rank
        always @(posedge clk) if (f_live) begin
            if (nt > j && tlist[32*j]) assert (f_tx_in && f_tx_ahead==j);
            if (nr > j && rlist[32*j]) assert (f_rx_in && f_rx_ahead==j);
        end
    end
