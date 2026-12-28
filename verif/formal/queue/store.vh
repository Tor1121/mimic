    // Data contract at the synchronous memory port. Reprogramming a
    // stream cancels outstanding work for that direction.
    wire reload_rx = h_we && h_addr == 7'h1f;
    wire [31:0] front = rx_head[32*rx_sm+:32];
    wire [15:0] selected = rx_top[rx_sm] ? front[31:16] : front[15:0];
    always @(posedge clk) if (f_past && rst_n) begin
        if (eng == E_RX) begin
            assert (c_re && !c_we && c_addr == 39 + 16*rx_sm);
            assert (!rx_have || f_rx);
        end
        if (f_rx) assert (m_wen && m_din == rx_word && m_bank == bank[2]);
        if (f_look) assert (m_bank == bank[2] &&
                            m_addr == (rx_bytes ? rx_word[10:1] : rx_word[9:0]));
        if (f_tx) assert (m_bank == bank[1]);
        if (eng == E_TX) assert (tx_have && !c_re && c_addr == 38 + 16*tx_sm);
        if (eng == E_LOOK) begin
            assert (ans_have);
            if (rx_bytes) assert (c_wdata == (ans_odd ? ans[15:8] : ans[7:0]));
            else assert (c_wdata == {ans,ans});
        end
        if ($past(rst_n && !reload_rx)) begin
            assert (rx_sm == $past(rx_sm));
            assert (rx_have == $past(eng == E_RX || (rx_have && !f_rx && !f_look)));
            if ($past(eng == E_RX))
                assert (rx_word == $past(rx_poke && front[26] ? front[15:0] : selected));
            else if (rx_have) assert ($stable(rx_word));
            assert (ans_have == $past(f_look || (ans_have && eng != E_LOOK)));
            if ($past(f_look)) assert (ans == m_dout && ans_odd == $past(rx_word[0]));
            else if (ans_have) assert ($stable(ans) && $stable(ans_odd));
        end
        if ($past(rst_n && !load_tx)) begin
            assert ($stable(tx_sm));
            assert (tx_have == $past((f_tx && (!tx_wide || tx_high)) ||
                                    (tx_have && eng != E_TX)));
            if ($past(f_tx)) assert (tx_word == m_dout);
            else if (tx_have) assert ($stable(tx_word));
        end
        cover (eng == E_TX && !tx_wide);
        cover (eng == E_LOOK && !rx_bytes);
        cover (f_rx && !rx_look && rx_top[rx_sm]);
    end
