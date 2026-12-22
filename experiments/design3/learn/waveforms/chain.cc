// SPDX-License-Identifier: Apache-2.0
// Two independent instances of the unmodified package. text inputs are
// reset, the external pins at the first chip and either the external
// host at the second chip or an intentional receive-only fault mask.
#include "Vchip.h"
#include "verilated.h"
#include <cstdint>
#include <cstdio>
#include <memory>

int main(int argc, char **argv) {
    VerilatedContext ctx;
    ctx.threads(1);
    ctx.commandArgs(argc,argv);
    auto a = std::make_unique<Vchip>(&ctx, "recorder");
    auto b = std::make_unique<Vchip>(&ctx, "serial");
    unsigned word, count=0;
    while (std::scanf("%x", &word)==1) {
        const unsigned mask=(word>>16)&255;
        const bool connected=(word>>25)&1;
        if ((word>>26) || (word&31) || (connected && mask>63)) return 2;
        if (connected && (a->uio_oe!=31 || b->uio_oe)) return 3;
        const unsigned wire=((a->uio_out&31)<<1) | (a->uo_out&1);
        a->ui_in=(word>>8)&255;
        a->uio_in=(word&224)|(a->uio_out&a->uio_oe&31);
        b->ui_in=mask^(connected?wire:0);
        b->uio_in=0;
        a->ena=b->ena=1;
        a->rst_n=b->rst_n=(word>>24)&1;
        a->clk=b->clk=0;
        a->eval();
        b->eval();
        ctx.timeInc(count%3==1 ? 10416 : 10417);
        a->clk=b->clk=1;
        a->eval();
        b->eval();
        ctx.timeInc(count%3==0 ? 10416 : 10417);
        std::printf("%02x%02x%02x %02x %02x%02x%02x\n",a->uio_oe,a->uo_out,a->uio_out,
                    b->ui_in,b->uio_oe,b->uo_out,b->uio_out);
        count++;
        if (ctx.gotFinish()) return 4;
    }
    if (!std::feof(stdin) || count==0) return 5;
    a->final();
    b->final();
    std::printf("DONE %u\n",count);
    return 0;
}
