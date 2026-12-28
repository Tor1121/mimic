    // Check byte assembly and selection at the SPI shift-register boundary.
    reg q_valid=0;
    reg [7:0] q_first;
    reg q_have=0;
    always @(posedge clk) begin
        q_valid <= 1;
        if (rst_n && q_have) assert (bus_wdata[7:0]==q_first && bus_wdata[23:16]==q_first);
        if (!rst_n || !selected || is_cmd) q_have <= 0;
        else if (rw && byte_end) begin
            q_have <= bytecnt==0;
            if (bytecnt==0) q_first <= rx_byte;
        end
        if (q_valid && rst_n && $past(rst_n && selected && rw && !is_cmd &&
                                       byte_end && is_fifo)) begin
            if ($past(hw==1 && bytecnt==0))
                assert (bus_we && bus_wdata=={4{$past(rx_byte)}});
            if ($past(hw==2 && bytecnt==1 && q_have))
                assert (bus_we && bus_wdata=={2{$past(rx_byte),$past(q_first)}});
        end
        if (rst_n && selected && !is_cmd && !rw && bitcnt==0 && is_fifo) begin
            if (hw==1 && bytecnt==0)
                assert (tx_next==(rx_top ? rword[31:24] : rword[7:0]));
            if (hw==2 && bytecnt==0)
                assert (tx_next==(rx_top ? rword[23:16] : rword[7:0]));
            if (hw==2 && bytecnt==1)
                assert (tx_next==(rx_top ? rword[31:24] : rword[15:8]));
        end
    end
