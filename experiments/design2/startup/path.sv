// Passive probe for the unchanged timed_pins.change_bus test with the SRAM macro.
`timescale 1ps/1ps
`define STORE tb.user_project.u_core.u_store
`define PORT tb.user_project.u_spi
module store_path;
    integer rise = 0, writes = 0;
    reg [1023:0] valid = 0;
    always @(posedge tb.clk) begin
        rise = rise + 1;
        if (^{tb.ena, tb.rst_n, tb.ui_in, tb.uio_in} === 1'bx)
            $fatal(1, "undriven pin at %0d", rise);
        if (`STORE.m_wen) begin
            if (`STORE.m_addr !== writes[9:0] || ^`STORE.m_din === 1'bx)
                $fatal(1, "write at %0d", rise);
            valid[`STORE.m_addr] = 1;
            writes = writes + 1;
        end
        if ((`STORE.m_ren && !valid[`STORE.m_addr]) !== (rise == 144930))
            $fatal(1, "unexpected read at %0d", rise);
        if (rise == 144929 && {`PORT.bus_re, `PORT.addr, tb.user_project.bus_rdata}
            !== {1'b1, 7'h1c, 32'h4000}) $fatal(1, "CRC flag");
        if (rise == 144930 && {`STORE.f_ahead, `STORE.m_addr} !== {1'b1, 10'd34})
            $fatal(1, "expected read of word 34");
        if (rise == 145177 && {`PORT.load_read, tb.user_project.bus_rdata}
            !== {1'b1, 32'h0000xxxx}) $fatal(1, "expected load from cache");
        #1;
        if ((^`STORE.ahead_q === 1'bx) !== (rise >= 144931))
            $fatal(1, "read-ahead register at %0d", rise);
        if (rise == 145177 && `PORT.rword !== 32'h0000xxxx)
            $fatal(1, "expected unwritten word");
        if ((tb.uo_out[3] === 1'bx) !== (rise >= 145179 && rise < 145184))
            $fatal(1, "SPI output at %0d", rise);
        if (rise == 145184 && writes == 34)
            $display("WITNESS 34 writes, cache X 144931, SPI load 145177, MISO X 145179..145183");
    end
endmodule
`undef STORE
`undef PORT
