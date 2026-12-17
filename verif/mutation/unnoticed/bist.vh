// SPDX-License-Identifier: Apache-2.0
// Insert in the functional SRAM model. Check the signals actually used
// by the memory, including the edge source and the write mask.
always @* begin
    assert (!A_BIST_EN);
    assert ({CLK_MUX, MEN_MUX, WEN_MUX, REN_MUX, ADDR_MUX, DIN_MUX, BM_MUX}
         == {A_CLK, A_MEN, A_WEN, A_REN, A_ADDR, A_DIN, A_BM});
end
