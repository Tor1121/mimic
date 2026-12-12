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
// The unit belongs to the machine that switched it on (raised EN), until EN
// is low again: only that machine's shifts step it and only that machine's
// writes change the controls. Machines that merely listen to the same line
// are attached too and keep shifting, on other clocks, while the owner's CRC
// runs; and a listener that gives up must not switch off a unit whose
// verdict another machine is waiting for. If two machines raise EN in the
// same clock the lower-numbered one gets it. sw/mimic/model.py (the "CRC
// unit" part of step()) is the specification; verif/lockstep compares the two.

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
    output wire [N_SM-1:0]   send,         // to its owner: enabled and in send mode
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
    localparam OW = $clog2(N_SM);
    reg [2:0]    vpin;              // latches of virtual output pins 24..26
    reg [OW-1:0] owner;             // the machine that switched the unit on
    reg [2:0]    vpin_n;
    reg [OW-1:0] owner_n;
    reg [2:0]    mk;
    integer m;
    always @* begin
        vpin_n = vpin;
        owner_n = owner;
        for (m = 0; m < N_SM; m = m + 1) begin
            mk = vpin_mask[3*m +: 3];
            if (vpin_n[0] && owner_n != m[OW-1:0])
                mk = 3'd0;                      // on, and somebody else's
            if (!vpin_n[0] && mk[0] && vpin_val[3*m])
                owner_n = m[OW-1:0];            // this write switches it on
            vpin_n = (vpin_n & ~mk) | (vpin_val[3*m +: 3] & mk);
        end
    end
    wire en   = vpin[VPIN_CRC_EN   - VPIN_CRC_LSB];
    wire snd  = vpin[VPIN_CRC_SEND - VPIN_CRC_LSB];
    wire setb = vpin[VPIN_CRC_SET  - VPIN_CRC_LSB];

    wire [31:0] poly      = setb ? poly_b : poly_a;
    wire        send_inv  = setb ? ctrl[9] : ctrl[1];

    // The start value: ones from the polynomial's lowest term upward, or
    // zero. It is worked out for each of the two sets from its own settings,
    // which stand still while a program runs, and SET chooses between the
    // two results. (Choosing the polynomial first and working the start
    // value out of the choice gives the same value, and was how this was
    // written until December 2026; but then SET, which a program moves, had
    // the whole of that work behind it, and every path from it was the
    // slowest in the chip.) The ones are spread in five doubling steps
    // instead of one bit at a time.
    function [31:0] span_of(input [31:0] p);
        reg [31:0] s;
        begin
            s = p;
            s = s | (s << 1);
            s = s | (s << 2);
            s = s | (s << 4);
            s = s | (s << 8);
            s = s | (s << 16);
            span_of = s;
        end
    endfunction
    wire [31:0] init_a = ctrl[0] ? span_of(poly_a) : 32'd0;
    wire [31:0] init_b = ctrl[8] ? span_of(poly_b) : 32'd0;
    wire [31:0] init   = setb ? init_b : init_a;

    // ----------------------------------------------------------- register
    reg [31:0] crc;
    reg        was_en;
    wire [31:0] now = (en & was_en) ? crc : init;

    // only the owner's shifts count; in send mode only the bits it takes from the unit
    wire        data_bit = step_bit[owner];
    wire        shift = snd ? sent[owner] : step[owner];
    wire        fb    = ~snd & (now[31] ^ data_bit);
    wire [31:0] next  = {now[30:0], 1'b0} ^ (fb ? poly : 32'd0);

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            vpin <= 3'd0;
            owner <= {OW{1'b0}};
            crc <= 32'd0;
            was_en <= 1'b0;
        end else begin
            vpin <= vpin_n;
            owner <= owner_n;
            was_en <= en;
            if (en)
                crc <= shift ? next : now;
        end
    end

    assign send     = (en & snd) ? ({{(N_SM-1){1'b0}}, 1'b1} << owner) : {N_SM{1'b0}};
    assign send_bit = en & (now[31] ^ send_inv);

    // OK: the register equals the residue of the set in use. The comparison is
    // 32 bits wide, and a machine reads its result as a pin in the same clock,
    // with a whole instruction behind it. So it is not made in that clock. It
    // is made one clock early, on the value the register is about to take, for
    // both sets, and kept in two flip-flops; SET then only chooses. In the
    // first clock of a run the register still reads its start value, and the
    // answer is that of the start value, which is worked out from the settings
    // alone. A residue that the host is writing in this very clock is taken
    // from the write sequencer's word, as the register will have it in the
    // next. (Until December 2026: `ok = en & (now == residue)`, with SET
    // choosing the residue first. The proof below is that this is the same.)
    wire [31:0] crc_d   = shift ? next : now;          // what the register takes while the unit is on
    wire [31:0] res_a_d = (sw_setup && sw_addr == A_CRC_RES_A) ? sw_data : res_a;
    wire [31:0] res_b_d = (sw_setup && sw_addr == A_CRC_RES_B) ? sw_data : res_b;
    reg         hit_a, hit_b;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            hit_a <= 1'b0;
            hit_b <= 1'b0;
        end else begin
            hit_a <= (crc_d == res_a_d);
            hit_b <= (crc_d == res_b_d);
        end
    end
    wire first_a = (init_a == res_a);
    wire first_b = (init_b == res_b);
    assign ok = en & (was_en ? (setb ? hit_b : hit_a) : (setb ? first_b : first_a));
    // the host reads the stored register: what a run left there stays
    // readable after EN falls, until the next run begins
    assign value    = crc;
    assign ctrl_rd  = {13'd0, vpin, 6'd0, ctrl};

`ifdef FORMAL
    // With the settings in flip-flops (LATCH = 0), by induction: OK is what the
    // comparison made in the same clock would give, on every clock and for any
    // writes of the host and of the machines (verif/formal/crc.sby).
    wire f_ok_ref = en & (now == (setb ? res_b : res_a));
    reg  f_past_valid = 1'b0;
    initial assume (!rst_n);
    always @(posedge clk) begin
        f_past_valid <= 1'b1;
        if (f_past_valid) assume (rst_n);
        if (f_past_valid && rst_n) begin
            assert (ok == f_ok_ref);
            if (was_en) begin                           // what makes the induction go through
                assert (hit_a == (crc == res_a));
                assert (hit_b == (crc == res_b));
            end
        end
        cover (f_past_valid && rst_n && ok && was_en && setb);
        cover (f_past_valid && rst_n && ok && !was_en);
    end
`endif
endmodule

`default_nettype wire
