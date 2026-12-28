// Source before masking, coding or MOV transforms. Use the selected
// instruction, including forced and EXEC words, even between ticks.
wire [4:0] base = cfg_pinctrl[19:15];
wire [4:0] relative_pin = base + instr[4:0];
wire [63:0] twice = {expected_base, expected_base};
always @* begin
    assert (pads_now == expected_now[15:0] && pins == expected_base);
    assert (pio_options[2] == expected_mode);
    if ((instr[15:13] == 2 && instr[7:5] == 0) ||
        (instr[15:13] == 5 && instr[2:0] == 0))
        assert (src_val == twice[base +: 32]);
    if (instr[15:13] == 1 && instr[6:5] == 1)
        assert (pin_bit == expected_base[relative_pin]);
    if (instr[15:13] == 1 && instr[6:5] == 0)
        assert (pin_bit == expected_now[instr[4:0]]);
    if (instr[15:13] == 0 && instr[7:5] == 6)
        assert (pin_bit == expected_now[cfg_execctrl[28:24]]);
end
