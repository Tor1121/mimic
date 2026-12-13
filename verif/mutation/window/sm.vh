// SPDX-License-Identifier: Apache-2.0
// Combinational obligations, including arbitrary machine state.
always @* begin
    assert (!osr_written || osr_cnt_e < pull_thresh);
    if (!active) begin
        assert (osr_final == osr);
        assert (osr_cnt_final == osr_cnt);
    end
    if (fl_go) assert ((rotl32(32'd4, w_base) & w_mask32) == 0);
    assert ((rotl32(32'd32, sideset_base) & ss_mask32) == 0);
end
