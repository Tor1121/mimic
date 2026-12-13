// SPDX-License-Identifier: Apache-2.0
module compare(input clk, rst_n, req, req_imem, input [6:0] req_addr,
               input [31:0] req_data, input [4:0] imem_ptr, input [3:0] imem_mask);
    `include "mimic_regs.vh"
    wire accept, sw_setup, sw_go;
    wire [6:0] sw_addr;
    wire [31:0] sw_data;
    wire [4:0] iw_addr;
    wire [3:0] iw_mask;
    mimic_seq gold(.*);
    wire take, setup, go;
    wire [6:0] addr;
    wire [31:0] data;
    wire [4:0] ptr;
    wire [3:0] mask;
    variant changed(.accept(take), .sw_setup(setup), .sw_go(go), .sw_addr(addr),
                    .sw_data(data), .iw_addr(ptr), .iw_mask(mask), .*);

    // One arbitrary implemented bit. The decode is fixed and can include
    // the captured IMEM pointer and mask. Global registers have no such
    // extra qualification and never decode CTRL or an SM address.
    (* anyconst *) reg [6:0] target;
    (* anyconst *) reg [4:0] word;
    (* anyconst *) reg [1:0] machine;
    wire hit = sw_addr == target &&
        (target != A_IMEM_DATA || (iw_addr == word && iw_mask[machine]));
    wire global_hit = sw_addr == target && target != A_CTRL &&
        (target < A_SM_BASE || target >= 7'h60) && target != A_IMEM_DATA;
    wire global_setup = sw_setup | !(sw_addr >= A_SM_BASE && sw_addr < 7'h60);
    wire [1:0] d = {2{sw_data[0]}};
    wire [1:0] flop, latch, normal, repeated;
    mimic_cfg #(.W(2),.RESET(2'b10),.LATCH(0)) f
        (.setup(sw_setup && hit),.go(sw_go && hit),.q(flop),.*);
    mimic_cfg #(.W(2),.RESET(2'b10),.LATCH(1)) l
        (.setup(sw_setup && hit),.go(sw_go && hit),.q(latch),.*);
    mimic_cfg #(.W(2),.RESET(2'b10),.LATCH(0)) g
        (.setup(sw_setup && global_hit),.go(sw_go && global_hit),.q(normal),.*);
    mimic_cfg #(.W(2),.RESET(2'b10),.LATCH(0)) r
        (.setup(global_setup && global_hit),.go(sw_go && global_hit),.q(repeated),.*);

    reg [1:0] age = 0;
    initial assume (!rst_n);
    always @(posedge clk) begin
        if (!rst_n) age <= 0;
        else begin
            if (age < 2) begin
                age <= age + 1;
                assume (!req); // SPI proof, and the store starts idle
            end
            assume (req_imem == (req_addr == A_IMEM_DATA));
            assert (take == accept);
            assert (flop == latch);
            assert (normal == repeated);
            if (age < 2) begin
                assert (!sw_setup && !sw_go);
                if (setup || go) assert (addr == A_CTRL && data == 0);
            end else assert ({setup,go} == {sw_setup,sw_go});
            if (sw_setup || sw_go) begin
                assert ({addr,data} == {sw_addr,sw_data});
                if (sw_addr == A_IMEM_DATA) assert ({ptr,mask} == {iw_addr,iw_mask});
            end
        end
    end
endmodule
