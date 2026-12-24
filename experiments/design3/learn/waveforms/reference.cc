// SPDX-License-Identifier: Apache-2.0
// A write-only receiver. These are the four fixed width fields, quad
// write switch and filter setting programmed by sample.receive. The
// unused return path is not connected to the sending chip.
#include "port-rtl.cc"
namespace {
cxxrtl_design::p_mimic__spi port;
void edge(unsigned level) {
    port.p_clk.set(level);
    port.step();
}
}
extern "C" void reset_port() {
    port.p_rst__n.set(0u);
    port.p_csn.set(1u);
    port.p_sck.set(0u);
    port.p_mosi.set(0u);
    port.p_dq__in.set(0u);
    port.p_filter.set(1u);
    port.p_hostw.set(0x249u);
    port.p_hostnib.set(1u);
    port.p_fifo__status.set(0u);
    port.p_bus__rdata.set(0u);
    edge(0);
    edge(1);
    edge(0);
    port.p_rst__n.set(1u);
    edge(1);
}
extern "C" unsigned receive(unsigned cable) {
    port.p_csn.set(cable&1u);
    port.p_sck.set((cable>>1)&1u);
    port.p_mosi.set((cable>>2)&1u);
    port.p_dq__in.set((cable>>3)&7u);
    edge(0);
    // The consumer sees the old registered write on this rising edge.
    const unsigned value = port.p_bus__wdata.get<unsigned>();
    const unsigned transfer = (port.p_bus__we.get<unsigned>()<<16)
        | (port.p_bus__re.get<unsigned>()<<17)
        | (port.p_dq__out__en.get<unsigned>()<<18)
        | ((value != (value&255u)*0x01010101u) ? (1u<<19) : 0u)
        | (port.p_bus__addr.get<unsigned>()<<8) | (value&255u);
    edge(1);
    return transfer;
}
