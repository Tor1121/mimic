// Little endian records (pads, op, addr, value), one clock per setup
// transaction then one record per constant level (value = clocks).
#include "Vreplay_top.h"
#include "Vreplay_top___024root.h"
#include <cstdio>
#include <cstring>
#include <cstdint>
struct Record { uint16_t pads; uint8_t op, addr; uint32_t value; };
int main(int argc, char **argv) {
    Verilated::commandArgs(argc, argv);
    Vreplay_top t;
    auto tick = [&](unsigned pads, unsigned op, unsigned addr, unsigned data) {
        t.clk = 0;
        t.eval();
        t.pads_in = pads;
        t.bus_we = op == 1;
        t.bus_re = op == 2;
        t.bus_addr = addr;
        t.bus_wdata = data;
        t.eval();
        unsigned result = t.bus_rdata;
        t.clk = 1;
        t.eval();
        return result;
    };
    t.rst_n = 0;
    for (int i=0; i<3; ++i) tick(0,0,0,0);
    t.rst_n = 1;
    tick(0,0,0,0);
    unsigned sm = atoi(argv[1]), irq = atoi(argv[2]), addr = 1, op = 2;
    uint64_t now = 0;
    // The generated top stores this design (including memories) inline.
    // Skip whole, silent cycles only after an exact state recurrence
    // under constant stimulus. Also require identical host poll state.
    unsigned char saved[sizeof(*t.rootp)];
    Record r;
    while (fread(&r,sizeof r,1,stdin)) {
        if (r.op == 4) {
            unsigned end = tick(r.pads,2,0x1f,0)&1023;
            tick(r.pads,1,0x1b,r.value);
            for (unsigned i=r.value;i<end;++i) {
                tick(r.pads,0,0,0);
                printf("%llu %u\n",(unsigned long long)now,tick(r.pads,2,0x1c,0));
            }
            continue;
        }
        if (r.op != 3) {
            unsigned v = tick(r.pads,r.op,r.addr,r.value);
            if (r.op == 2 && v != r.value) return 2;
            continue;
        }
        unsigned snapshot = 0, next = 16;
        for (unsigned k=0; k<r.value; ++k,++now) {
            if (r.value>128 && k>=next && addr==1 && op==2) {
                if (!snapshot || k>=snapshot*2) {
                    memcpy(saved,t.rootp,sizeof saved);
                    snapshot=k;
                } else if (!memcmp(saved,t.rootp,sizeof saved)) {
                    unsigned period = k-snapshot;
                    unsigned skip = (r.value-1-k)/period*period;
                    k+=skip;
                    now+=skip;
                    next=r.value;
                }
            }
            if (addr!=1 && addr!=4) snapshot=0; // possible output
            unsigned v = tick(r.pads,argc>3 ? 0 : op,addr,op==1 ? irq : 0);
            if (argc>3) continue; // dedicated store stream
            if (addr == 1) {
                addr = !(v & (256<<sm)) ? 0x27+16*sm : irq ? 4 : 1;
            } else if (addr == 4 && op == 2 && (v & irq)) {
                printf("%llu -1\n",(unsigned long long)now);
                op = 1; snapshot = 0;
            } else {
                if (addr != 4) printf("%llu %u\n",(unsigned long long)now,v);
                addr = 1;
                op = 2;
            }
        }
    }
    t.final();
}
