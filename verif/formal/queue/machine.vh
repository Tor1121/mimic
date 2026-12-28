    // All instructions, even during a background refill. Use shifts,
    // independently of the implementation's shared rotate network.
    wire [5:0] count_q = instr[4:0] == 0 ? 32 : instr[4:0];
    wire [31:0] incoming_q = cfg_shiftctrl[18] ?
        (isr >> count_q) | (in_val << (32-count_q)) :
        (isr << count_q) | (in_val & (32'hffffffff >> (32-count_q)));
    reg prior_q = 0;
    always @(posedge clk) begin
        prior_q <= 1;
        if (prior_q && rst_n && $past(rst_n && tx_pop))
            assert (osr == $past(tx_data));
        if (rst_n) begin
            if (tx_pop) assert (!tx_empty && active && osr_final == tx_data);
            if (rx_push) begin
                assert (!rx_full && evaluate);
                assert (instr[15:13] == 2 || instr[15:13] == 4);
                assert (rx_data == (instr[15:13] == 2 ? incoming_q : isr));
            end
            if (evaluate && instr[15:13] == 4 && instr[7:0] == 8'h20)
                assert (rx_push == !rx_full);
            if (evaluate && instr[15:13] == 4 && instr[7:0] == 8'ha0 && !autopull)
                assert (tx_pop == !tx_empty);
            cover (tx_pop && evaluate && op == OP_OUT);
            cover (tx_pop && evaluate && instr[7:0] == 8'ha0 && instr[15:13] == 4);
            cover (rx_push && op == OP_IN);
            cover (rx_push && instr[15:13] == 4);
        end
    end
