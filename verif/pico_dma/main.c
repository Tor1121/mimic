#include "hardware/sync.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "pico/stdlib.h"
#include "pico/multicore.h"
#include "pico/stdio_usb.h"
#include "hardware/clocks.h"
#include "hardware/dma.h"
#include "hardware/pio.h"
#include "hardware/structs/nvic.h"
#include "hardware/structs/systick.h"
#include "bench.pio.h"
#include "vectors.h"
#include "crc.h"
#include "templates.h"

#include "deadlines.h"
static const char *names[] = {"uart",   "spi",  "record", "capacity", "eth",
                              "memory", "ping", "can",    "ls",       "fs"};
enum { N = 10000, CHANNELS = 6, MASK = (1 << CHANNELS) - 1 };
static uint mhz, samples, iterations, nwords, response_ticks, dut_mask, peer_mask;
static uint32_t waveform[160], received[6500], expected[18], fcs;
static uint8_t bytes_ring[1024] __attribute__((aligned(1024)));
static uint32_t lookup[256] __attribute__((aligned(1024)));
static uint16_t *capture;
static uint16_t *const scratch_table = (uint16_t *)0x20020000;
static uint16_t latency[N];
static uint32_t can_received[98];
static volatile uint32_t usb_received[4];
static volatile uint pieces, busy, worst_handler, partial;
enum mode { BASE, NORMAL, HIGH, POLL };
static const char *modes[] = {"base", "normal", "high", "poll"};
static enum mode mode;
static uint chunk;
static volatile uint poll_request, poll_ready, poll_ticks;
enum { ACK_BITS = 0x569a5999u, ACK_END = 0x20u };
static bool failed;

static inline uint ticks(uint start) { return (start - systick_hw->cvr) & 0xffffff; }

// CAN and USB run at different times. Reuse the CAN table for the
// last 16 wire levels, so the short last push costs one lookup.
static inline __attribute__((always_inline)) void consume(uint width) {
    uint32_t input = pio0->rxf[0];
    uint i = pieces;
    uint value = fold_usb(width, i, input, partial, scratch_table);
    if (i == 64 / width - 1) {
        pio0->txf[0] = value;
        pio0->txf[0] = ACK_BITS;
        pio0->txf[0] = ACK_END;
    } else {
        partial = value;
    }
    // The short first push also carries the preceding PID in its high half.
    usb_received[i & 3] = width == 16 ? (uint16_t)input : input;
    pieces = i + 1;
}

static inline __attribute__((always_inline)) void serve(uint width) {
    uint t = systick_hw->cvr;
    consume(width);
    uint cost = ticks(t);
    if (cost > worst_handler)
        worst_handler = cost;
}

static void __not_in_flash_func(packet_irq)(void) { serve(32); }
static void __not_in_flash_func(packet_irq16)(void) { serve(16); }

// Core 0 owns request, core 1 owns ready. A bad SETUP produces no
// words, so stop on release even if the FIFO is still empty.
static void __not_in_flash_func(poll_packets)(void) {
    save_and_disable_interrupts();
    systick_hw->rvr = 0xffffff;
    systick_hw->cvr = 0;
    systick_hw->csr = 5;
    for (;;) {
        while (!poll_request)
            __wfe();
        __dmb();
        uint width = poll_request;
        uint t = systick_hw->cvr;
        __dmb();
        poll_ready = 1;
        __sev();
        while (poll_request) {
            if (!(pio0->fstat & (1u << PIO_FSTAT_RXEMPTY_LSB))) {
                if (width == 32)
                    consume(32);
                else
                    consume(16);
            }
        }
        poll_ticks = ticks(t);
        __dmb();
        poll_ready = 0;
        __sev();
    }
}

static void poll_set(uint width) {
    __dmb();
    poll_request = width;
    __sev();
    while (poll_ready != (width != 0))
        __wfe();
    __dmb();
}

static void __not_in_flash_func(other_irq)(void) {
    uint t = systick_hw->cvr;
    pio1->irq = 1;
    asm volatile(".rept 96\nnop\n.endr" ::: "memory");
    busy = ticks(t);
}

// Same count, same launch instructions, with and without the job. SysTick
// runs at clk_sys, including time in exceptions. No USB IRQ in this window.
static uint __attribute__((noipa)) __not_in_flash_func(window)(uint loops, uint dut, uint peer) {
    uint t = systick_hw->cvr;
    pio0->ctrl = dut | (dut << 8);
    pio1->ctrl = peer | (peer << 8);
    asm volatile("1: nop\nsub %0, #1\nbne 1b" : "+l"(loops)::"cc", "memory");
    return ticks(t);
}

static void reset_case(void) {
    for (uint i = 0; i < CHANNELS; ++i)
        hw_clear_bits(&dma_hw->ch[i].al1_ctrl, 1);
    dma_hw->abort = MASK;
    while (dma_hw->abort & MASK)
        tight_loop_contents();
    dma_sniffer_disable();
    for (uint i = 0; i < 2; ++i) {
        PIO p = i ? pio1 : pio0;
        p->ctrl = 0;
        p->inte0 = 0;
        p->irq = 255;
        pio_clear_instruction_memory(p);
        // Release in groups of five. pins() sets levels before driving again.
        pio_sm_set_consecutive_pindirs(p, 0, 0, 16, false);
    }
    dut_mask = peer_mask = 1;
    nwords = 0;
    partial = pieces = busy = worst_handler = 0;
}

static void pins(PIO p, uint first, uint count, uint initial) {
    for (uint i = first; i < first + count; ++i)
        pio_gpio_init(p, i);
    uint mask = ((1u << count) - 1) << first;
    pio_sm_set_pins_with_mask(p, 0, initial << first, mask);
    pio_sm_set_consecutive_pindirs(p, 0, first, count, true);
}

#define PROGRAM(p, name)                                                                               \
    uint base = pio_add_program(p, &name##_program);                                                   \
    pio_sm_config c = name##_program_get_default_config(base)

static void preload(PIO p, uint sm, uint value, enum pio_src_dest dest) {
    pio_sm_put(p, sm, value);
    pio_sm_exec(p, sm, pio_encode_pull(false, true));
    if (dest != pio_osr)
        pio_sm_exec(p, sm, pio_encode_mov(dest, pio_osr));
}

static void transfer(uint ch, const volatile void *from, volatile void *to, uint count, uint size,
                     uint pace, bool inc_r, bool inc_w, uint chain, bool start) {
    dma_channel_config c = dma_channel_get_default_config(ch);
    channel_config_set_transfer_data_size(&c, size);
    channel_config_set_read_increment(&c, inc_r);
    channel_config_set_write_increment(&c, inc_w);
    channel_config_set_dreq(&c, pace);
    channel_config_set_chain_to(&c, chain);
    channel_config_set_sniff_enable(&c, ch == 1 && dma_hw->sniff_ctrl);
    dma_channel_configure(ch, &c, to, from, count, start);
}

static void receive(PIO p, uint sm, void *buffer, uint words) {
    nwords = words;
    transfer(5, &p->rxf[sm], buffer, words, DMA_SIZE_32, pio_get_dreq(p, sm, false), false, true, 5,
             true);
}

static void table_dma(uint sm, bool cyclic) {
    // The address is generated by the receiver. A read starts the next
    // address transfer only once its result has reached the TX FIFO.
    transfer(1, NULL, &pio0->txf[sm], 1, cyclic ? DMA_SIZE_16 : DMA_SIZE_32,
             pio_get_dreq(pio0, sm, true), false, false, cyclic ? 0 : 1, false);
    if (cyclic) {
        // Preserve the 98 destuffed bits as bit 1 of successive lookup
        // addresses. The two incrementing addresses advance in lockstep.
        transfer(2, can_received, &dma_hw->ch[1].al3_read_addr_trig, 1, DMA_SIZE_32, DREQ_FORCE, true,
                 false, 2, false);
        transfer(0, &pio0->rxf[sm], can_received, 1, DMA_SIZE_32, pio_get_dreq(pio0, sm, false), false,
                 true, 2, true);
    } else {
        transfer(0, &pio0->rxf[sm], &dma_hw->ch[1].al3_read_addr_trig, 1, DMA_SIZE_32,
                 pio_get_dreq(pio0, sm, false), false, false, 0, true);
    }
}

static void serial_job(bool spi) {
    float div = mhz / (spi ? 4.f : 8.f);
    pins(pio0, 4, 3, spi ? 4 : 1);
    if (spi) {
        PROGRAM(pio0, spi);
        sm_config_set_out_pins(&c, 4, 1);
        sm_config_set_sideset_pins(&c, 5);
        sm_config_set_out_shift(&c, false, false, 32);
        sm_config_set_clkdiv(&c, div);
        pio_sm_init(pio0, 0, base, &c);
        pio_sm_put(pio0, 0, 999);
        {
            PROGRAM(pio1, spi_scope);
            sm_config_set_in_pins(&c, 4);
            sm_config_set_in_shift(&c, false, true, 8);
            pio_sm_init(pio1, 0, base, &c);
        }
    } else {
        PROGRAM(pio0, serial);
        sm_config_set_out_pins(&c, 4, 1);
        sm_config_set_sideset_pins(&c, 4);
        sm_config_set_clkdiv(&c, div);
        pio_sm_init(pio0, 0, base, &c);

        {
            PROGRAM(pio1, uart_scope);
            sm_config_set_clkdiv(&c, div);
            sm_config_set_in_pins(&c, 4);
            sm_config_set_in_shift(&c, true, true, 9);
            pio_sm_init(pio1, 0, base, &c);
        }
    }
    // APB replicates each narrow write across the FIFO word. Both shift
    // directions can therefore use the same byte ring.
    dma_channel_config source = dma_channel_get_default_config(0);
    channel_config_set_ring(&source, false, 10);
    channel_config_set_transfer_data_size(&source, DMA_SIZE_8);
    channel_config_set_dreq(&source, DREQ_PIO0_TX0);
    dma_channel_configure(0, &source, &pio0->txf[0], bytes_ring + 512, 1000, true);
    receive(pio1, 0, received, 1000);
    iterations = mhz * 11000 / 4;
}

static void record_job(uint count) {
    pins(pio1, 0, 16, 0);
    {
        PROGRAM(pio1, pattern);
        sm_config_set_out_pins(&c, 0, 16);
        sm_config_set_clkdiv(&c, mhz / 2.f);
        pio_sm_init(pio1, 0, base, &c);
    }
    PROGRAM(pio0, record);
    sm_config_set_clkdiv(&c, mhz / 2.f);
    sm_config_set_in_shift(&c, true, true, 32);
    sm_config_set_fifo_join(&c, PIO_FIFO_JOIN_RX);
    pio_sm_init(pio0, 0, base, &c);
    receive(pio0, 0, capture, count / 2);
    iterations = (count + 32) * mhz / 4;
}

// GP0/1 are peer to DUT, GP4/5 DUT to peer. Never drive against a pad.
static uint symbols;
static void emit(uint level) {
    if (!(symbols & 7))
        waveform[symbols / 8] = 0;
    waveform[symbols / 8] |= level << (4 * (symbols % 8));
    ++symbols;
}

static void mark(uint index, uint line) { waveform[index / 8] |= line << (4 * (index % 8)); }

static void instruments(float symbol_div, bool loaded, bool i2c) {
    pins(pio1, 0, 4, waveform[0] & 3);
    pins(pio0, 4, 2, 0);
    {
        PROGRAM(pio1, play);
        sm_config_set_clkdiv(&c, symbol_div);
        sm_config_set_out_pins(&c, 0, 4);
        sm_config_set_out_shift(&c, true, true, 32);
        sm_config_set_fifo_join(&c, PIO_FIFO_JOIN_TX);
        pio_sm_init(pio1, 0, base, &c);
        transfer(4, waveform, &pio1->txf[0], symbols / 8, DMA_SIZE_32, DREQ_PIO1_TX0, true, false, 4,
                 true);
    }
    {
        PROGRAM(pio1, timer);
        sm_config_set_jmp_pin(&c, 4);
        pio_sm_init(pio1, 2, base, &c);
    }
    if (loaded) {
        PROGRAM(pio1, load);
        pio_sm_init(pio1, 3, base, &c);
        pio_set_irq0_source_enabled(pio1, pis_interrupt0, true);
    }
    peer_mask = loaded ? 15 : 7;
    if (i2c) {
        PROGRAM(pio1, i2c_scope);
        sm_config_set_in_pins(&c, 4);
        sm_config_set_in_shift(&c, true, true, 2);
        pio_sm_init(pio1, 1, base, &c);
        receive(pio1, 1, received, 64);
    }
}

// Full clk_sys sample rate. The first stored pair is one clock past
// the first high. Keep the fractional phase when checking a long burst.
static void observe(uint ticks_to_keep) {
    PROGRAM(pio1, observe);
    sm_config_set_in_pins(&c, 4);
    sm_config_set_in_shift(&c, true, true, 32);
    sm_config_set_fifo_join(&c, PIO_FIFO_JOIN_RX);
    pio_sm_init(pio1, 1, base, &c);
    peer_mask |= 2;
    response_ticks = ticks_to_keep;
    receive(pio1, 1, received, (ticks_to_keep + 15) / 16);
}

static uint pair(uint i) { return (received[i / 16] >> (2 * (i % 16))) & 3; }

static uint eth_div(void) {
    return mhz == 48 ? 307 : 800; // /256, four ticks per bit
}

static void ethernet_job(bool echo, bool loaded, bool corrupt) {
    uint d = eth_div();
    pins(pio0, 4, 2, 0);
    {
        PROGRAM(pio0, manchester);
        sm_config_set_clkdiv(&c, d / 256.f);
        sm_config_set_sideset_pins(&c, 4);
        sm_config_set_out_shift(&c, true, true, 8);
        sm_config_set_fifo_join(&c, PIO_FIFO_JOIN_TX);
        pio_sm_init(pio0, 0, base + manchester_offset_start, &c);
    }
    uint bytes = echo ? sizeof reply : sizeof ether;
    if (echo) {
        PROGRAM(pio0, match);
        sm_config_set_clkdiv(&c, d / 256.f);
        sm_config_set_in_shift(&c, false, false, 32);
        sm_config_set_mov_status(&c, STATUS_TX_LESSTHAN, 1);
        pio_sm_init(pio0, 1, base, &c);
        dut_mask |= 2;
        symbols = 0;
        for (uint i = 0; i < 16; i++)
            emit(0);
        for (uint i = 0; i < sizeof ping * 8; i++) {
            uint bit = (ping[i / 8] >> (i % 8)) & 1;
            if (!(i % 32))
                expected[i / 32] = 0;
            expected[i / 32] = (expected[i / 32] << 1) | ((request_frame[i / 8] >> (i % 8)) & 1);
            bit ^= corrupt && i == 550;
            emit(bit ? 1 : 2);
            emit(bit ? 2 : 1);
        }
        mark(symbols - 4, 8);
        emit(4);
        while (symbols % 8)
            emit(0);
        instruments(d / 128.f, loaded, false);
        transfer(0, expected, &pio0->txf[1], 18, DMA_SIZE_32, DREQ_PIO0_TX1, true, false, 0, true);
        transfer(1, answer_frame, &pio0->txf[0], bytes, DMA_SIZE_8, DREQ_PIO0_TX0, true, false, 1,
                 true);
    } else {
        dma_sniffer_set_data_accumulator(~0u);
        dma_sniffer_enable(1, DMA_SNIFF_CTRL_CALC_VALUE_CRC32R, false);
        dma_sniffer_set_output_invert_enabled(true);
        dma_sniffer_set_output_reverse_enabled(true);
        transfer(3, &fcs, &pio0->txf[0], 4, DMA_SIZE_8, DREQ_PIO0_TX0, true, false, 3, false);
        transfer(2, &dma_hw->sniff_data, &fcs, 1, DMA_SIZE_32, DREQ_FORCE, false, false, 3, false);
        transfer(1, ether + 8, &pio0->txf[0], 1000, DMA_SIZE_8, DREQ_PIO0_TX0, true, false, 2, false);
        transfer(0, ether, &pio0->txf[0], 8, DMA_SIZE_8, DREQ_PIO0_TX0, true, false, 1, true);
        pio0->irq_force = 1 << 5;
    }
    observe((bytes * 32 * d + 255) / 256);
    iterations = mhz * (echo ? 140 : 830) / 4;
}

static bool manchester_ok(const uint8_t *bytes, uint length) {
    // Accommodate unknown initial phase of the fractional divider.
    for (uint phase = 0; phase < 256; phase++) {
        uint i;
        for (i = 0; i < length * 16; i++) {
            uint sample = ((2 * i + 1) * eth_div() + phase) / 256 - 1;
            uint bit = (bytes[i / 16] >> ((i / 2) % 8)) & 1;
            if (pair(sample) != ((bit ^ (i & 1)) ? 1 : 2))
                break;
        }
        if (i == length * 16)
            return true;
    }
    return false;
}

static void i2c_byte(uint byte, uint ack_line) {
    for (int i = 7; i >= -1; --i) {
        uint bit = i < 0 ? ack_line : (byte >> i) & 1;
        emit(bit);
        emit(bit | 2);
    }
}

static void memory_job(uint index, bool loaded, bool corrupt) {
    PROGRAM(pio0, memory);
    sm_config_set_in_shift(&c, false, false, 32);
    sm_config_set_out_shift(&c, true, false, 32);
    sm_config_set_out_pins(&c, 4, 1);
    sm_config_set_set_pins(&c, 4, 1);
    sm_config_set_sideset_pins(&c, 5);
    pio_sm_init(pio0, 0, base, &c);
    preload(pio0, 0, 0xa0, pio_y);
    pio_sm_put(pio0, 0, pio_encode_jmp(memory_offset_prepare) << 8);
    pio_sm_put(pio0, 0, (uintptr_t)lookup >> 10);
    pio_sm_put(pio0, 0, 0xa1 | (pio_encode_jmp(0) << 8));
    pio_sm_put(pio0, 0, pio_encode_jmp(memory_offset_read) << 8);
    table_dma(0, false);
    symbols = 0;
    emit(3);
    emit(3);
    emit(2);
    i2c_byte(corrupt ? 0xa2 : 0xa0, 1);
    i2c_byte(index, 1);
    emit(1);
    emit(3);
    emit(2);
    i2c_byte(0xa1, 1);

    uint start = symbols;
    for (uint i = 0; i < 4; ++i)
        i2c_byte(255, i == 3);
    mark(start, 12);
    emit(0);
    emit(2);
    emit(3);
    while (symbols % 8)
        emit(3);
    instruments(mhz * 5, loaded, true);
    iterations = mhz * 710 / 4;
}

static bool memory_ok(uint index) {
    // 27 clocks through the address phases plus the repeated START rise.
    for (uint i = 0; i < 64; i++) {
        uint sample = received[i] >> 30;
        if (i < 28) {
            if (sample != (i == 8 || i == 17 || i == 27 ? 2 : 0))
                return false;
        } else {
            uint byte = (index + (i - 28) / 9) ^ 0xb5, bit = (i - 28) % 9;
            if (sample != (bit == 8 ? 0 : ((byte >> (7 - bit)) & 1)))
                return false;
        }
    }
    return true;
}

static void can_job(bool loaded, bool corrupt) {
    float div = (uint)(mhz * 16 + .5f) / 256.f;
    {
        PROGRAM(pio0, destuff);
        sm_config_set_clkdiv(&c, div);
        sm_config_set_jmp_pin(&c, 0);
        pio_sm_init(pio0, 0, base, &c);
    }
    PROGRAM(pio0, can_crc);
    sm_config_set_clkdiv(&c, div);
    sm_config_set_set_pins(&c, 4, 1);
    sm_config_set_in_shift(&c, false, true, 30);
    sm_config_set_out_shift(&c, true, false, 32);
    pio_sm_init(pio0, 1, base, &c);
    preload(pio0, 1, 97, pio_y);
    preload(pio0, 1, 0, pio_osr);
    table_dma(1, true);
    dut_mask = 3;
    symbols = 0;
    for (uint i = 0; i < 12; i++)
        emit(1);
    uint n = corrupt ? sizeof can_bad : sizeof can_good;
    for (uint i = 0; i < n; i++)
        emit(corrupt ? can_bad[i] : can_good[i]);
    mark(symbols - 10, 8);
    mark(symbols - 10, 4);
    while (symbols % 8)
        emit(1);
    instruments(div * 32, loaded, false);
    observe(3 * mhz);
    iterations = mhz * 320 / 4;
}

static uint levels(const uint8_t *v, uint count) {
    uint result = 0;
    while (count--)
        result = (result << 1) | (*v++ & 1);
    return result;
}

static void usb_job(bool full, bool loaded, uint corrupt, bool control, uint variant) {
    uint d = (mhz * 256 + (full ? 24 : 3)) / (full ? 48 : 6);
    const uint8_t *v = variant ? data1 : data0;
    PROGRAM(pio0, endpoint);
    if (chunk == 16) {
        pio0->instr_mem[base + endpoint_offset_pieces] = pio_encode_set(pio_y, 3);
        pio0->instr_mem[base + endpoint_offset_middle] =
            pio_encode_set(pio_x, 13) | pio_encode_delay(1);
    }
    sm_config_set_clkdiv(&c, d / 256.f);
    sm_config_set_in_shift(&c, false, false, 32);
    sm_config_set_out_pins(&c, 4, 2);
    pio_sm_init(pio0, 0, base, &c);
    preload(pio0, 0, nrzi(0x10002d80u, 32), pio_y);
    preload(pio0, 0, nrzi(0xc380, 16), pio_osr);
    pio_sm_exec(pio0, 0, pio_encode_set(pio_x, 31));
    sm_config_set_out_shift(&c, true, true, 32);
    pio_sm_set_config(pio0, 0, &c);
    if (control) {
        pio_sm_put(pio0, 0, levels(v + 80, 16));
        pio_sm_put(pio0, 0, ACK_BITS);
        pio_sm_put(pio0, 0, ACK_END);
    } else if (mode != POLL) {
        pio_set_irq0_source_enabled(pio0, pis_sm0_rx_fifo_not_empty, true);
    }
    symbols = 0;
    for (uint i = 0; i < 12; i++)
        emit(2);
    for (uint i = 0; i < sizeof setup; i++)
        emit(setup[i] ^ ((corrupt == 2 && i == 31) ? 3 : 0));
    for (uint i = 0; i < 8; i++)
        emit(2);
    uint start = symbols;
    for (uint i = 0; i < sizeof data0; i++)
        emit(v[i] ^ ((corrupt == 1 && i == 95) ? 3 : 0));
    mark(start + 79, 8);
    mark(start + 98, 4);
    while (symbols % 8)
        emit(2);
    instruments(d / 64.f, loaded, false);
    observe((19 * 4 * d + 255) / 256);
    iterations = mhz * (full ? 32 : 140) / 4;
}

static bool usb_ok(bool full) {
    uint d = (mhz * 256 + (full ? 24 : 3)) / (full ? 48 : 6);
    for (uint i = 0; i < sizeof ack; i++) {
        if (pair(((4 * i + 2) * d) / 256 - 1) != ack[i])
            return false;
    }
    return true;
}

struct result {
    uint elapsed, irq, load, handler, delay, arm, core1;
    bool ok;
};

static struct result trial(enum job j, bool loaded, bool control, uint corrupt, uint variant) {
    uint start = systick_hw->cvr;
    reset_case();
    uint index = 16 + variant;
    switch (j) {
    case UART:
    case SPI:
        serial_job(j == SPI);
        break;
    case RECORD:
    case CAPACITY:
        record_job(j == RECORD ? 1000 : samples);
        break;
    case ETH:
    case PING:
        ethernet_job(j == PING, loaded, corrupt);
        break;
    case MEMORY:
        memory_job(index, loaded, corrupt);
        break;
    case CAN:
        can_job(loaded, corrupt);
        break;
    case LS:
    case FS:
        usb_job(j == FS, loaded, corrupt, control, variant);
        break;
    }
    uint arm = ticks(start);
    uint saved = nvic_hw->iser;
    uint mask = (1u << PIO0_IRQ_0) | (1u << PIO1_IRQ_0);
    nvic_hw->icer = saved;
    nvic_hw->icpr = mask;
    nvic_hw->iser = mask;
    __dsb();
    bool polling = mode == POLL && !control;
    if (polling)
        poll_set(chunk);
    uint elapsed = window(iterations, dut_mask, peer_mask);
    if (polling)
        poll_set(0);
    nvic_hw->icer = mask;
    pio0->ctrl = pio1->ctrl = 0;
    nvic_hw->iser = saved;
    bool seen = j >= MEMORY && !pio_sm_is_rx_fifo_empty(pio1, 2);
    uint delay = seen ? 1 + 2 * pio_sm_get(pio1, 2) : 0;
    bool ok = (busy != 0) == loaded && elapsed < 0xf00000;
    if (j >= MEMORY)
        ok &= dma_hw->ch[4].transfer_count == 0;
    if (j == UART || j == SPI)
        ok &= dma_hw->ch[0].transfer_count == 0;
    if (j == ETH)
        ok &= !memcmp(&fcs, ether + 1008, 4);
    if (corrupt) {
        ok &= !seen &&
              (j == MEMORY ? !dma_hw->ch[5].transfer_count : dma_hw->ch[5].transfer_count == nwords);
        if (j == MEMORY)
            for (uint i = 0; i < 64; i++)
                ok &= !received[i];
    } else {
        ok &= dma_hw->ch[5].transfer_count == 0;
        if (j >= MEMORY)
            ok &= seen;
        if (j == UART || j == SPI)
            for (uint i = 0; i < 1000; i++)
                ok &= j == UART ? (received[i] >> 23) == (256 | ether[i + 8])
                                : received[i] == ether[i + 8];
        if (j == RECORD || j == CAPACITY)
            for (uint i = 0; i < nwords * 2; i++)
                ok &= capture[i] == (uint16_t)~i;
        if (j == ETH || j == PING)
            ok &= manchester_ok(j == ETH ? ether : reply, j == ETH ? sizeof ether : sizeof reply);
        if (j == MEMORY)
            ok &= memory_ok(index);
        if (j == CAN) {
            for (uint i = 0; i < 98; i++)
                ok &= ((can_received[i] >> 1) & 1) == can_raw[i];
            uint width = 0;
            while (width < response_ticks && pair(width) == 1)
                width++;
            ok &= width + 3 >= 2 * mhz && width <= 2 * mhz + 2;
            while (width < response_ticks)
                ok &= !pair(width++);
        }
        if (j >= LS) {
            const uint8_t *v = variant ? data1 : data0;
            ok &= usb_ok(j == FS) && pieces == (control ? 0 : 64 / chunk);
            if (!control)
                for (uint i = 0; i < 64 / chunk; i++)
                    ok &= usb_received[i] == levels(v + 16 + chunk * i, chunk);
        }
    }
    if (polling)
        ok &= poll_ticks >= elapsed && poll_ticks < 0xf00000;
    return (struct result){elapsed, polling ? 0 : pieces,     busy, worst_handler, delay,
                           arm,     polling ? poll_ticks : 0, ok};
}

static int compare(const void *a, const void *b) { return *(const uint16_t *)a - *(const uint16_t *)b; }

static void run(enum job j, bool loaded) {
    uint count = j >= MEMORY ? N : 4;
    uint irq = 0, handler = 0, load_min = ~0u, load_max = 0, late = 0, errors = 0;
    uint64_t total = 0, baseline = 0, control = 0, arms = 0, core1 = 0;
    if (j == CAN)
        for (uint i = 0; i < 65536; i++)
            scratch_table[i] = can_step(i);
    if (j >= MEMORY)
        errors += !trial(j, loaded, false, 1, 0).ok;
    if (j >= LS)
        errors += !trial(j, loaded, false, 2, 0).ok;
    for (uint i = 0; i < count; i++) {
        struct result a = trial(j, loaded, true, 0, i & 1);
        struct result b = trial(j, loaded, false, 0, i & 1);
        uint saved = nvic_hw->iser;
        nvic_hw->icer = saved;
        baseline += window(iterations, 0, 0);
        nvic_hw->iser = saved;
        arms += b.arm;
        core1 += b.core1;
        total += b.elapsed;
        control += a.elapsed;
        irq += b.irq;
        handler = MAX(handler, b.handler);
        load_min = MIN(load_min, b.load);
        load_max = MAX(load_max, b.load);
        latency[i] = b.delay;
        late += !on_time(j, b.delay, mhz);
        errors += !a.ok || !b.ok || b.delay > 65535;
    }
    qsort(latency, count, sizeof(*latency), compare);
    failed |= errors || late;
    printf(
        "CASE %s %u %u %s %u n=%u units=%u loops=%u arm=%llu idle=%llu dma=%llu total=%llu core1=%llu "
        "irq=%u handler=%u busy_min=%u busy_max=%u min=%u mid_lo=%u mid_hi=%u max=%u "
        "late=%u errors=%u %s\n",
        names[j], mhz, loaded, modes[mode], chunk, count,
        j == CAPACITY ? samples : (j < MEMORY ? 1000 : 1), iterations, arms, baseline, control, total,
        core1, irq, handler, load_min, load_max, latency[0], latency[count / 2 - 1], latency[count / 2],
        latency[count - 1], late, errors, errors || late ? "FAIL" : "PASS");
}

int main(void) {
    stdio_init_all();
    while (!stdio_usb_connected())
        sleep_ms(10);
    sleep_ms(500);
    puts("PICO-DMA 2");
    extern void *_sbrk(int);
    extern char __StackLimit;
    // Use the remaining main SRAM, including the CAN table, for one capture.
    uintptr_t start = (uintptr_t)_sbrk(0);
    uint bytes = (uintptr_t)&__StackLimit - start;
    capture = _sbrk(bytes);
    samples = bytes / 4 * 2;
    if ((uintptr_t)capture != start || start > (uintptr_t)scratch_table ||
        (uintptr_t)&__StackLimit != 0x20040000 || (start & 3)) {
        puts("FAIL RAM layout\nEND PICO-DMA FAIL");
        return 1;
    }
    systick_hw->rvr = 0xffffff;
    systick_hw->cvr = 0;
    systick_hw->csr = 5;
    multicore_launch_core1(poll_packets);
    irq_set_exclusive_handler(PIO1_IRQ_0, other_irq);

    for (uint i = 0; i < 1000; i++)
        bytes_ring[(512 + i) % 1024] = ether[i + 8];
    build_crc();
    ping_frame(request_frame, 0);
    ping_frame(answer_frame, 1);
    for (uint i = 0; i < 256; i++) {
        uint word = 0;
        for (uint k = 0; k < 32; k++)
            word |= ((((i + k / 8) ^ 0xb5) >> (7 - k % 8) & 1)) << k;
        lookup[i] = word;
    }
    for (uint pass = 0; pass < 2; pass++) {
        if (!pass)
            set_sys_clock_48mhz();
        else
            set_sys_clock_khz(125000, true);
        mhz = clock_get_hz(clk_sys) / 1000000;
        mode = BASE;
        chunk = 0;
        irq_set_priority(PIO1_IRQ_0, 0);
        for (enum job j = UART; j < LS; j++) {
            run(j, false);
            if (j >= MEMORY)
                run(j, true);
        }
        build_tail(scratch_table);
        for (enum job j = LS; j <= FS; j++)
            for (mode = NORMAL; mode <= POLL; mode++) {
                irq_set_priority(PIO0_IRQ_0, mode == HIGH ? 0 : 0x80);
                irq_set_priority(PIO1_IRQ_0, mode == HIGH ? 0x80 : 0);
                for (chunk = 32; chunk >= 16; chunk /= 2) {
                    irq_handler_t handler = chunk == 32 ? packet_irq : packet_irq16;
                    irq_set_exclusive_handler(PIO0_IRQ_0, handler);
                    run(j, false);
                    run(j, true);
                    irq_remove_handler(PIO0_IRQ_0, handler);
                }
            }
    }
    reset_case();
    printf("END PICO-DMA %s\n", failed ? "FAIL" : "PASS");
    for (;;)
        sleep_ms(1000);
}
