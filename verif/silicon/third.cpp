// Verilator bridge for the repository's lockstep shell. One call per rising edge.
#include "Vtb_core.h"
#include "Vtb_core___024root.h"
#include <cstdint>

static Vtb_core *top;
#define TB(name) top->rootp->tb_core__DOT__##name
#define CORE(name) TB(dut__DOT__##name)
#define CELL(i,name) CORE(g_sm__BRA__##i##__KET____DOT__u_sm__DOT__##name)

extern "C" void reset_core() {
    if (top) { top->final(); delete top; }
    top = new Vtb_core;
    top->eval();
    for (int i=0; i<3; ++i) {
        TB(clk)=1; top->eval();
        TB(clk)=0; top->eval();
    }
    TB(rst_n)=1; top->eval();
    TB(clk)=1; top->eval();
}

extern "C" void edge(unsigned pads, unsigned op, unsigned addr, uint32_t data, uint32_t *p) {
    TB(clk)=0; top->eval();
    TB(pads_in)=pads;
    TB(bus_we)=op==1;
    TB(bus_re)=op==2;
    if (op) { TB(bus_addr)=addr; TB(bus_wdata)=data; }
    top->eval();
    *p++ = op==2 ? TB(bus_rdata) : 0;
    TB(clk)=1; top->eval();
    *p++ = TB(pads_out);
    *p++ = TB(pads_oe);
    *p++ = TB(v_irq);
    *p++ = TB(v_fdebug);
    *p++ = TB(v_sm_enable);
    *p++ = CORE(pio_compat);
    *p++ = CORE(input_stage);
    *p++ = TB(v_imem_ptr);
#define MACHINE(i) \
    *p++ = CELL(i,pc); *p++ = CELL(i,x); *p++ = CELL(i,y); \
    *p++ = CELL(i,isr); *p++ = CELL(i,osr); \
    *p++ = CELL(i,isr_cnt); *p++ = CELL(i,osr_cnt); *p++ = CELL(i,delay); \
    *p++ = CELL(i,exec_instr); *p++ = CELL(i,exec_valid); *p++ = CELL(i,forced); \
    *p++ = CELL(i,phase); *p++ = CELL(i,wait_index); *p++ = CELL(i,child_blocked); \
    *p++ = CELL(i,div_cnt); *p++ = CELL(i,div_frac); *p++ = CELL(i,div_late); \
    *p++ = CELL(i,cfg_clkdiv); *p++ = CELL(i,cfg_execctrl); \
    *p++ = CELL(i,cfg_shiftctrl); *p++ = CELL(i,cfg_pinctrl);
    MACHINE(0)
    MACHINE(1)
    MACHINE(2)
    MACHINE(3)
    // Logical FIFO order, as in verif/lockstep/test_lockstep.py.
    const unsigned join[] = {CELL(0,cfg_shiftctrl)>>30, CELL(1,cfg_shiftctrl)>>30,
                             CELL(2,cfg_shiftctrl)>>30, CELL(3,cfg_shiftctrl)>>30};
    for (int i=0; i<4; ++i) {
        for (int rx=0; rx<2; ++rx) {
            unsigned n = ((rx ? TB(v_rx_cnt) : TB(v_tx_cnt)) >> (4*i)) & 15;
            unsigned rd = ((rx ? TB(v_rx_rd) : TB(v_tx_rd)) >> (3*i)) & 7;
            bool joined = join[i] & (1<<rx);
            *p++ = n;
            for (unsigned j=0; j<8; ++j) {
                unsigned idx = (rx && !joined ? 4 : 0) + ((rd+j) & (joined ? 7 : 3));
                *p++ = j<n ? TB(v_fifo_mem)[8*i+idx] : 0;
            }
        }
    }
}
