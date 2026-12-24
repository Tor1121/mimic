// SPDX-License-Identifier: Apache-2.0
// Two packages. External inputs change on falling edges. Record levels
// after a 2.5 ns cable delay, still before the next active clock edge.
#include "Vchip.h"
#include "verilated.h"
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <memory>

int main(int argc, char **argv) {
    const bool quad = argc==2 && !std::strcmp(argv[1],"--quad");
    if (argc != 1 && !quad) return 7;
    VerilatedContext ctx;
    ctx.threads(1);
    ctx.commandArgs(argc,argv);
    auto a = std::make_unique<Vchip>(&ctx, "sender");
    auto b = std::make_unique<Vchip>(&ctx, "scope");
    unsigned w, n=0;
    while (std::scanf("%x", &w)==1) {
        if (w>>(quad ? 15 : 14)) return 2;
        const bool watch = w & 8192;
        const unsigned fault = (w>>10 & 7) | (w>>11 & 8);
        if (watch && ((w&63)!=9 || !(w&512))) return 3;
        if (!watch && (fault || (w&256))) return 4;
        a->ui_in = w&7;
        b->ui_in = (w>>3 & 7) | (n ? b->ui_in & 248 : 0);
        a->ena=b->ena=1;
        a->rst_n=b->rst_n=w>>9 & 1;
        a->clk=b->clk=0;
        a->eval();
        b->eval();
        const unsigned oe=a->uio_oe;
        const unsigned usb=(oe&12) ? (a->uio_out>>2 & 3) : (w>>6 & 3);
        const unsigned wire=usb|((a->uio_out & oe & (quad?48:16))>>2);
        a->uio_in = (usb<<2) | (w>>8 & 1);
        a->eval();
        ctx.timeInc(2500);
        const unsigned cable = watch ? (wire^fault) : 2;
        b->uio_in = cable;
        if (quad) {
            const unsigned low = b->uio_out & b->uio_oe & 240;
            b->ui_in = (b->ui_in & 7) | (low >> 1) | ((b->uo_out&1)<<7);
            b->uio_in |= low;
        }
        b->eval();
        std::printf("%02x%02x%02x%02x%02x%02x%02x\n",
            oe,a->uio_out,a->uo_out,b->uio_oe,b->uio_out,b->uo_out,cable);
        ctx.timeInc(n%3==1 ? 7916 : 7917);
        a->clk=b->clk=1;
        a->eval();
        b->eval();
        ctx.timeInc(n%3==0 ? 10416 : 10417);
        ++n;
        if (ctx.gotFinish()) return 5;
    }
    if (!std::feof(stdin) || !n) return 6;
    a->final();
    b->final();
    std::printf("DONE %u\n",n);
    return 0;
}
