// SPDX-License-Identifier: Apache-2.0
reg fresh = 0, captured = 0, read_pending = 0;
initial assume (!rst_n);
always @(posedge clk) begin
    if (!rst_n) begin
        fresh <= 0;
        captured <= 0;
        read_pending <= 0;
    end else begin
        // A read on an idle cycle cannot reach any consumer next cycle.
        read_pending <= m_ren;
        assert (read_pending == (last_rd != F_NONE));
        if (!read_pending)
            assert ({ahead,pg_data,tx_word,ans} == {ahead_q,pg_data_q,tx_word_q,ans_q});

        // The first response bypasses ans_q. By the next clock the
        // bypassed value has also been registered for a delayed response.
        if (last_rd == F_LOOK) captured <= 1;
        if (ans_have && !captured) assert (last_rd == F_LOOK);
        if (eng == E_LOOK && !captured) assert (ans == m_dout);

        // LOOK writes can choose an arbitrary address, unlike a stream.
        assert (!rx_wr || (rx_have && rx_poke));
        assert (!rx_poke || rx_look);
        assert (!rx_have || rx_run);
        if (rx_run && !rx_look) assert (rx_left != 0);

        if (f_look) fresh <= 1;
        if (eng == E_LOOK) assert (fresh);
        if (ans_have) assert (fresh);
    end
end

// Startup lemma for the sequencer. Allow a read or write of CTRL on
// release and either value of seq_idle. No engine request can compete.
reg [1:0] age = 0;
always @(posedge clk) begin
    if (!rst_n) age <= 0;
    else if (age < 2) begin
        age <= age + 1;
        if (age == 0) assume (h_addr == A_CTRL);
        else assume (!h_we && !h_re);
        assert (!wait_q && eng == E_NONE);
        assert (!c_we || c_addr == A_CTRL);
    end
end
