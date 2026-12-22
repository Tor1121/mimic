// SPDX-License-Identifier: Apache-2.0
// Independent of the choice of arbitration. This checks the word data
// sampled from the synchronous SRAM. A writer can change a later word.
wire write_jump = we && !h_bus && addr >= 32 && addr < 96 && addr[3:0] == 4;
wire continue_owner = busy && !jump;
wire [47:0] seq_value = {sw_addr, sw_data, iw_ptr, iw_mask};
reg prev_fetch, prev_sent, prev_setup, prev_have, prev_continue, prev_jmp;
reg [5:0] saved_word;
reg [15:0] saved_data;
reg [47:0] prev_seq, expected_seq;

always @(posedge clk) begin
    prev_fetch <= f_page;
    prev_sent <= eng_imem;
    prev_setup <= setup;
    prev_have <= have;
    prev_continue <= continue_owner;
    prev_jmp <= write_jump;
    saved_word <= word;
    saved_data <= pg_data;
    prev_seq <= seq_value;
    expected_seq <= {7'h10, 16'b0, pg_data, word[4:0], serving};
end

always @* begin
    if (!second && rst_n) begin
        if (f_page) begin
            assert (busy && !have && word < 32 && !jump);
            assert (m_ren && !m_wen);
            assert (m_addr == {pg_page, word[4:0]});
        end
        if (eng_imem) begin
            assert (busy && !jump && have && word < 32 && !f_page);
            assert (we && !h_bus && addr == 7'h10 && seq_accept);
            assert (eng_ptr == word[4:0] && eng_mask == serving);
            assert (data == {16'd0,pg_data});
        end
        if (we && !h_bus && addr == 7'h10) assert (eng_imem);
        if (write_jump) begin
            assert (busy && word == 32 && !jump && idle && !have);
            // A later access to the store window replaces a deferred
            // host transfer. The engine can use the core bus then.
            if (wait_q) assert ((h_we || h_re) && h_addr >= 7'h1b && h_addr <= 7'h1f);
            assert (addr == (7'h24 + {1'b0,owner,4'b0}) && data == 0);
        end
    end
    if (second) begin
        if (was_reset) assert (!busy && !jump && !have && !setup && !go);
        else begin
            if (prev_continue) assert (busy && word == saved_word + prev_sent);
            else if (busy) assert (word == 0);
            // Writes go through one setup clock and one open clock.
            assert (go == prev_setup);
            if (prev_sent) assert (setup && seq_value == expected_seq);
            if (prev_setup) assert (seq_value == prev_seq);
            assert (jump == prev_jmp);
            assert (have == (prev_fetch || (prev_have && !prev_sent)));
            if (prev_fetch) assert (pg_data == m_dout);
            if (prev_have && !prev_sent) assert (pg_data == saved_data);
        end
    end
end
