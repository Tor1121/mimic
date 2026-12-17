// SPDX-License-Identifier: Apache-2.0
// The only changed input bits are bit 2 during fl_go and side bit 5.
// Both rotations permute bits. Check their destinations against both
// consumers, including wrap and priority of side-set over normal writes.
always @* begin
    if (fl_go) begin
        assert ((rotate_to_pads(32'd4, align) & ip_mask & ~ss_pins) == 0);
        assert ((rotate_to_pads(32'd4, align) & id_mask & ~ss_dirs) == 0);
    end
    assert ((rotl32(32'd32, sideset_base) & ss_pins) == 0);
    assert ((rotl32(32'd32, sideset_base) & ss_dirs) == 0);
end
