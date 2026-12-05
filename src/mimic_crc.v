// SPDX-License-Identifier: Apache-2.0
//
// mimic_crc: one bit-serial CRC unit, shared by the state machines.
//
// The register shifts left. For each data bit,
//     fb  = reg[31] ^ bit
//     reg = (reg << 1) ^ (fb ? POLY : 0)
// A CRC of width W lives in the top W bits, with its polynomial written
// left-aligned, so one register serves every width up to 32. Bits arrive in
// the order they are on the wire, which covers both the "reflected" CRCs
// (USB, Ethernet, 1-Wire) and the plain ones (CAN, SD card, XMODEM).
//
// A machine with SMx_EXTCTRL.CRC set is attached: each one-bit IN or OUT it
// executes is a data bit for the unit, and its SET PINS and side-set, with
// a base of 24, 25 or 26, write three virtual output pins that are the
// unit's controls:
//     pin 24  EN    0: the register holds its start value   1: it runs
//     pin 25  SEND  a one-bit OUT takes its bit from the top of the register
//                   (through the SEND_INV option) instead of from the OSR,
//                   and the register shifts with zeros coming in
//     pin 26  SET   which of the two parameter sets (A or B) is in use
// Every machine can read two virtual input pins:
//     pin 24  OK    the register equals the residue of the selected set
//     pin 25  BIT   the bit SEND would put on the wire next
// Both read 0 while EN is 0, and only attached machines drive the controls,
// so with EXTCTRL = 0 everywhere the pin map is what it was without the unit.
//
// The start value is zero or ones across the CRC's width. The width is not
// stored: a W-bit polynomial written left-aligned has its constant term (always
// 1) at bit 32 - W, so "ones from the lowest set bit of POLY upward" is the
// start value. The register takes the start value of the set selected *now*
// until EN has been high for a whole clock, so a single SET PINS can pick the
// set and start the unit.
//
// One step per clock. If two attached machines shift in the same clock, the
// higher-numbered one's bit is used. sw/mimic/model.py (the "CRC unit" part
// of step()) is the specification; verif/lockstep compares the two.

`default_nettype none

module mimic_crc #(
    parameter N_SM = 4,
    parameter LATCH = 1
) (
    input  wire              clk,
    input  wire              rst_n,

    // configuration: the write sequencer's word, for a global register
    input  wire              sw_setup,
    input  wire              sw_go,
    input  wire [6:0]        sw_addr,
    input  wire [31:0]       sw_data,

    // from the state machines
    input  wire [N_SM*3-1:0] vpin_val,     // the attached machines' writes to pins 24..26
    input  wire [N_SM*3-1:0] vpin_mask,
    input  wire [N_SM-1:0]   step,         // executed a one-bit IN, or OUT of its own data
    input  wire [N_SM-1:0]   step_bit,
    input  wire [N_SM-1:0]   sent,         // executed a one-bit OUT that took the unit's bit

    // to the state machines
    output wire              send,         // enabled and in send mode
    output wire              send_bit,     // virtual input pin 25
    output wire              ok,           // virtual input pin 24

    // to the host
    output wire [31:0]       value,        // CRC_REG: the register as stored
    output wire [31:0]       ctrl_rd       // CRC_CTRL
);
`include "mimic_regs.vh"

    // ------------------------------------------------------- configuration
    wire [31:0] poly_a, poly_b, res_a, res_b;
    wire [9:0]  ctrl;
    mimic_cfg #(.LATCH(LATCH)) u_poly_a (
        .clk(clk), .rst_n(rst_n), .d(sw_data), .q(poly_a),
        .setup(sw_setup & (sw_addr == A_CRC_POLY_A)), .go(sw_go & (sw_addr == A_CRC_POLY_A)));
    mimic_cfg #(.LATCH(LATCH)) u_res_a (
        .clk(clk), .rst_n(rst_n), .d(sw_data), .q(res_a),
        .setup(sw_setup & (sw_addr == A_CRC_RES_A)), .go(sw_go & (sw_addr == A_CRC_RES_A)));
    mimic_cfg #(.LATCH(LATCH)) u_poly_b (
        .clk(clk), .rst_n(rst_n), .d(sw_data), .q(poly_b),
        .setup(sw_setup & (sw_addr == A_CRC_POLY_B)), .go(sw_go & (sw_addr == A_CRC_POLY_B)));
    mimic_cfg #(.LATCH(LATCH)) u_res_b (
        .clk(clk), .rst_n(rst_n), .d(sw_data), .q(res_b),
        .setup(sw_setup & (sw_addr == A_CRC_RES_B)), .go(sw_go & (sw_addr == A_CRC_RES_B)));
    mimic_cfg #(.W(10), .MASK(CRC_CTRL_WMASK[9:0]), .LATCH(LATCH)) u_ctrl (
        .clk(clk), .rst_n(rst_n), .d(sw_data[9:0]), .q(ctrl),
        .setup(sw_setup & (sw_addr == A_CRC_CTRL)), .go(sw_go & (sw_addr == A_CRC_CTRL)));

    // ----------------------------------------------------------- controls
    reg [2:0] vpin;                 // latches of virtual output pins 24..26
    reg [2:0] vpin_n;
    integer m;
    always @* begin
        vpin_n = vpin;
        for (m = 0; m < N_SM; m = m + 1)
            vpin_n = (vpin_n & ~vpin_mask[3*m +: 3]) | (vpin_val[3*m +: 3] & vpin_mask[3*m +: 3]);
    end
    wire en   = vpin[VPIN_CRC_EN   - VPIN_CRC_LSB];
    wire snd  = vpin[VPIN_CRC_SEND - VPIN_CRC_LSB];
    wire setb = vpin[VPIN_CRC_SET  - VPIN_CRC_LSB];

    wire [31:0] poly      = setb ? poly_b : poly_a;
    wire [31:0] residue   = setb ? res_b  : res_a;
    wire        init_ones = setb ? ctrl[8] : ctrl[0];
    wire        send_inv  = setb ? ctrl[9] : ctrl[1];

    // ones from the polynomial's lowest term upward
    reg [31:0] span;
    integer i;
    always @* begin
        span[0] = poly[0];
        for (i = 1; i < 32; i = i + 1)
            span[i] = span[i-1] | poly[i];
    end
    wire [31:0] init = init_ones ? span : 32'd0;

    // ----------------------------------------------------------- register
    reg [31:0] crc;
    reg        was_en;
    wire [31:0] now = (en & was_en) ? crc : init;

    // the highest-numbered machine that offers a data bit
    reg data_bit;
    integer k;
    always @* begin
        data_bit = 1'b0;
        for (k = 0; k < N_SM; k = k + 1)
            if (step[k])
                data_bit = step_bit[k];
    end
    // in send mode only the bits taken from the unit move it
    wire        shift = snd ? |sent : |step;
    wire        fb    = ~snd & (now[31] ^ data_bit);
    wire [31:0] next  = {now[30:0], 1'b0} ^ (fb ? poly : 32'd0);

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            vpin <= 3'd0;
            crc <= 32'd0;
            was_en <= 1'b0;
        end else begin
            vpin <= vpin_n;
            was_en <= en;
            if (en)
                crc <= shift ? next : now;
        end
    end

    assign send     = en & snd;
    assign send_bit = en & (now[31] ^ send_inv);
    assign ok       = en & (now == residue);
    // the host reads the stored register: what a run left there stays
    // readable after EN falls, until the next run begins
    assign value    = crc;
    assign ctrl_rd  = {13'd0, vpin, 6'd0, ctrl};
endmodule

`default_nettype wire
