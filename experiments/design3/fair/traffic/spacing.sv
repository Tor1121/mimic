// SPDX-License-Identifier: Apache-2.0
// Lower bounds in detected SCK rises. The command byte costs eight
// rises before data. Every read side effect uses the first rise of
// a word, every write the last. Include aborted and malformed words.
module separation(input wire clk, sck, csn, mosi, filter, input wire [2:0] dq_in,
                  input wire [11:0] hostw, input wire [1:0] hostnib,
                  input wire [7:0] fifo_status, input wire [31:0] bus_rdata);
    wire we, re, cmd, wr, rise;
    wire [1:0] octet;
    wire [2:0] bitpos;
    wire [6:0] addr;
    mimic_spi dut(.clk(clk), .rst_n(1'b1), .sck(sck), .csn(csn), .mosi(mosi),
                  .filter(filter), .dq_in(dq_in), .hostw(hostw), .hostnib(hostnib),
                  .fifo_status(fifo_status), .bus_rdata(bus_rdata),
                  .bus_we(we), .bus_re(re), .bus_addr(addr), .sck_rise(rise),
                  .is_cmd(cmd), .rw(wr), .bitcnt(bitpos), .bytecnt(octet));

    wire fifo = addr >= 32 && addr < 96 && addr[3:1]==3;
    wire pulse = we || re;
    wire first = bitpos==0 && octet==0;
    wire [3:0] narrow = (wr ? bitpos[2] : first) ? 1 : 2;
    wire [3:0] serial = wr ? 8-bitpos : first ? 1 : bitpos==0 ? 8 : 9-bitpos;
    wire [3:0] any_left = cmd ? 9-bitpos : fifo ? narrow : serial;
    wire [3:0] other_left = cmd ? 9-bitpos : fifo ? 8 : serial;
    reg ready=0, took;
    reg [3:0] a, b;
    always @(posedge clk) begin
        ready <= 1;
        a <= any_left;
        b <= other_left;
        took <= rise;
    end
    always @* if (ready) begin
        assert(any_left>=1 && any_left<=9 && other_left>=any_left && other_left<=9);
        if (pulse) begin
            assert(we!=re && took);
            assert(a==1);
            if (!fifo) assert(b==1);
            assert(any_left>=(fifo ? 2 : 8));
            assert(other_left>=8);
        end else begin
            assert(any_left+took>=a);
            assert(other_left+took>=b);
        end
    end
endmodule
