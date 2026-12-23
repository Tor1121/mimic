// SPDX-License-Identifier: Apache-2.0
//
// mimic_seq: the write sequencer in front of everything held in latches
// (configuration registers and program memories, see mimic_cfg.v).
//
// A write is captured into flip-flops and then held for three clocks:
//
//   clock    1: sw_setup   the word and its address are on sw_data / sw_addr
//   clock    2: sw_go      the addressed latch is open
//   clock    3:            nothing moves yet
//
// so the data and the address decode of a latch are still for a whole clock
// before its enable rises and a whole clock after it falls. A write that
// arrives during clocks 1 or 2 is refused (`accept` stays low). Two writes
// of the host's never meet here: the SPI interface's words are at least 16
// clocks apart. A write of the host's can meet a page word of the store's
// engine, and then the store puts it on the bus again when this sequencer
// is free (src/mimic_store.v, `wait_q`): no write of the host's is lost.
//
// For a write to the program memories the sequencer also takes a copy of the
// memory pointer and machine mask, so that the host may move the pointer
// while the write is under way.
//
// The properties at the end are proven by induction (verif/formal/seq.sby).

`default_nettype none

module mimic_seq #(
    parameter N_SM = 4
) (
    input  wire            clk,
    input  wire            rst_n,
    input  wire            req,          // a write to sequenced state, this clock
    input  wire            req_imem,     // ... and it is to the program memories
    input  wire [6:0]      req_addr,
    input  wire [31:0]     req_data,
    input  wire [4:0]      imem_ptr,
    input  wire [N_SM-1:0] imem_mask,
    output wire            accept,       // the write is taken
    output reg             sw_setup,
    output reg             sw_go,
    output reg  [6:0]      sw_addr,
    output reg  [31:0]     sw_data,
    output reg  [4:0]      iw_addr,
    output reg  [N_SM-1:0] iw_mask
);
    assign accept = req && !sw_setup && !sw_go;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            sw_setup <= 1'b0;
            sw_go    <= 1'b0;
            sw_addr  <= 7'd0;
            sw_data  <= 32'd0;
            iw_addr  <= 5'd0;
            iw_mask  <= {N_SM{1'b0}};
        end else begin
            sw_setup <= accept;
            sw_go    <= sw_setup;
            if (accept) begin
                sw_addr <= req_addr;
                sw_data <= req_data;
                if (req_imem) begin
                    iw_addr <= imem_ptr;
                    iw_mask <= imem_mask;
                end
            end
        end
    end

`ifdef FORMAL
    // Everything a latch enable or a latch data input is made of.
    wire [6+32+5+N_SM:0] f_held = {sw_addr, sw_data, iw_addr, iw_mask};
    reg  [6+32+5+N_SM:0] f_prev;
    reg                  f_past_valid = 1'b0, f_live = 1'b0;
    reg                  f_go_prev = 1'b0, f_setup_prev = 1'b0, f_accept_prev = 1'b0;
    reg  [31:0]          f_req_data;
    reg  [6:0]           f_req_addr;

    initial assume (!rst_n);
    always @(posedge clk) begin
        f_past_valid  <= 1'b1;
        f_live        <= f_past_valid && rst_n;
        f_prev        <= f_held;
        f_go_prev     <= sw_go;
        f_setup_prev  <= sw_setup;
        f_accept_prev <= accept;
        f_req_data    <= req_data;
        f_req_addr    <= req_addr;
        if (f_past_valid) assume (rst_n);

        // (the previous clock must have been out of reset too: f_live)
        if (f_live && rst_n) begin
            // 1. Nothing a latch sees moves at the edge that opens it ...
            if (sw_go)
                assert (f_held == f_prev);
            // 2. ... nor at the edge that closes it.
            if (f_go_prev)
                assert (f_held == f_prev);
            // 3. The enable is one clock long and follows a set-up clock.
            assert (sw_go == f_setup_prev);
            assert (!(sw_go && f_go_prev));
            assert (!(sw_go && sw_setup));
            // 4. A set-up clock carries exactly the write that was accepted.
            assert (sw_setup == f_accept_prev);
            if (sw_setup) begin
                assert (sw_data == f_req_data);
                assert (sw_addr == f_req_addr);
            end
        end
        // Reachable: a write taken, one refused, and writes as close together
        // as the sequencer allows.
        cover (f_live && rst_n && sw_go && req && !accept);
        cover (f_live && rst_n && f_go_prev && accept);
    end
`endif

endmodule

`default_nettype wire
