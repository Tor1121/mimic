// SPDX-License-Identifier: Apache-2.0
reg fresh = 0;
initial assume (!rst_n);
always @(posedge clk) begin
    if (!rst_n) fresh <= 0;
    else begin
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
