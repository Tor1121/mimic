// Linear part of the USB receiver. Each push holds 16 or 32 levels,
// earliest level in bit 15 or 31. No knowledge of the peer payload enters this table.
#include <stdint.h>

static uint16_t contribution[8][256];

static uint16_t encoded_crc(uint64_t levels) {
    unsigned previous = 1; // last symbol of DATA0 PID
    uint16_t crc = 0xffff, result = 0;
    for (int i = 63; i >= 0; --i) {
        unsigned next = (levels >> i) & 1;
        unsigned bit = next == previous;
        crc = (crc >> 1) ^ (((crc ^ bit) & 1) ? 0xa001 : 0);
        previous = next;
    }
    for (int i = 0; i < 16; ++i) {
        previous ^= (crc >> i) & 1; // complemented CRC, zero changes level
        result = (result << 1) | previous;
    }
    return result;
}

static void build_crc(void) {
    uint16_t initial = encoded_crc(0);
    for (unsigned n = 0; n < 8; ++n)
        for (unsigned v = 0; v < 256; ++v)
            contribution[n][v] = encoded_crc((uint64_t)v << (56 - 8 * n)) ^ (n ? initial : 0);
}

static inline uint32_t update(unsigned n, uint32_t bits) {
    return contribution[n][bits >> 24] ^ contribution[n + 1][(bits >> 16) & 255] ^
           contribution[n + 2][(bits >> 8) & 255] ^ contribution[n + 3][bits & 255];
}

static uint16_t can_step(unsigned index) {
    unsigned feedback = (index ^ (index >> 15)) & 1;
    return (index & 0x7ffe) ^ (feedback ? 0x4599 : 0);
}

static inline uint32_t update16(unsigned n, uint32_t bits) {
    return contribution[n][(bits >> 8) & 255] ^ contribution[n + 1][bits & 255];
}

// The final 16 wire levels select one combined contribution. Build once
// per clock setting, after the CAN cases have released the scratch RAM.
static void build_tail(uint16_t *tail) {
    for (unsigned i = 0; i < 65536; i++)
        tail[i] = update16(6, i);
}

static inline __attribute__((always_inline)) uint32_t fold_usb(unsigned width, unsigned i,
                                                               uint32_t input, uint32_t partial,
                                                               const uint16_t *tail) {
    if (i == 64 / width - 1) {
        uint32_t value = partial ^ tail[(uint16_t)input];
        return width == 32 ? value ^ update16(4, input >> 16) : value;
    }
    return width == 32 ? update(0, input) : partial ^ update16(2 * (i & 3), input);
}
