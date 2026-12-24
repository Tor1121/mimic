// SPDX-License-Identifier: Apache-2.0
// Named interface exceptions. Check actual paths across the core.
module pair(
    input [6:0] bus_addr, sw_addr,
    input bus_we, sw_setup,
    input [31:0] sw_data,
    input [3:0] iw_mask,
    input [4:0] iw_addr,
    input [2047:0] mem,
    input [19:0] pc,
    input [15:0] phys,
    input [7:0] irq,
    input [6:0] h_addr,
    input h_we,
    input [31:0] h_wdata,
    input [7:0] pio_compat,
    input line_on, match_q, match_b_q, crc_send_bit, crc_ok, aux_send_bit, aux_ok,
    input [115:0] exec_bits,
    input [91:0] ext_bits
);
    wire [31:0] pins;
    wire [11:0] hostw;
    wire [3:0] force_v;
    wire [63:0] mem_instr;
    wire [2047:0] next_mem;
    wire [127:0] next_exec, next_ext;
    edge_core core(.*);
    wire [15:0] virtual_inputs = {1'b0,match_b_q,aux_send_bit,aux_ok,line_on,match_q,crc_send_bit,crc_ok,irq};
    always @* assert (pins == {pio_compat[3] ? 16'd0 : virtual_inputs,phys});
    wire outputs = pio_compat[0] && !(h_we && h_addr == 7'h6a && !h_wdata[0]);
    genvar g, w;
    generate for (g=0; g<4; g=g+1) begin
        wire [28:0] ec = exec_bits[29*g +: 29];
        wire [22:0] ext = ext_bits[23*g +: 23];
        wire [31:0] old_exec = {1'b0,ec[28:5],2'b0,ec[4:0]};
        wire [31:0] old_ext = {ext[22:21],1'b0,ext[20:0],8'b0};
        wire [31:0] ec_word = (sw_setup && sw_addr == 7'h21+16*g) ? sw_data : old_exec;
        wire [31:0] ext_word = (sw_setup && sw_addr == 7'h28+16*g) ? sw_data : old_ext;
        wire [511:0] bank = mem[g*512 +: 512];
        always @* begin
            assert (mem_instr[16*g +: 16] == bank[16*pc[g*5 +: 5] +: 16]);
            assert (hostw[3*g +: 3] == old_ext[10:8]);
            assert (force_v[g] == (bus_we && bus_addr == 7'h24+16*g));
            assert (next_exec[32*g +: 32] == (ec_word & (outputs ? 32'h7fffff9f : 32'h7f01ff9f)));
            assert (next_ext[32*g +: 32] == (ext_word & 32'hdfffff00));
        end
        for (w=0; w<32; w=w+1) begin
            wire write = sw_setup && sw_addr == 16 && iw_mask[g] && iw_addr == w;
            always @* assert (next_mem[g*512+w*16 +: 16] ==
                              (write ? sw_data[15:0] : bank[w*16 +: 16]));
        end
    end endgenerate
endmodule
