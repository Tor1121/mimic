// DUT templates, built independently from the peer wire generator.
// This responder deliberately accepts one fixed echo, including its FCS.
#include <stdint.h>
#include <string.h>

static uint8_t request_frame[72], answer_frame[72];

static void ping_frame(uint8_t *p, int answer) {
    const uint8_t local[] = {2, 0, 77, 105, 109, 99}, remote[] = {2, 0, 1, 2, 3, 4};
    const uint8_t ip[] = {8, 0,    0x45, 0,   0,   46, 0, 7,   64,  0,  64,
                          1, 0x4c, 0x7d, 169, 254, 77, 1, 169, 254, 77, 77};
    const uint8_t echo[] = {8, 0, 0x9d, 0x79, 0x12, 0x34, 0, 1};
    memset(p, 0x55, 7);
    p[7] = 0xd5;
    memcpy(p + 8, answer ? remote : local, 6);
    memcpy(p + 14, answer ? local : remote, 6);
    memcpy(p + 20, ip, sizeof ip);
    memcpy(p + 42, echo, sizeof echo);
    if (answer) {
        p[37] = 77;
        p[41] = 1;
        p[42] = 0;
        p[44] = 0xa5;
    }
    for (unsigned i = 0; i < 18; i++)
        p[50 + i] = i;
    uint32_t crc = 0xffffffff;
    for (unsigned i = 8; i < 68; i++) {
        crc ^= p[i];
        for (unsigned j = 0; j < 8; j++)
            crc = (crc >> 1) ^ ((crc & 1) ? 0xedb88320 : 0);
    }
    for (unsigned i = 0; i < 4; i++)
        p[68 + i] = ~crc >> (8 * i);
}

// First sample in the high bit. EP0 at address zero has token CRC5 0x02.
// DATA0 and ACK include the complemented PID nibble.
static uint32_t nrzi(uint32_t input, unsigned count) {
    unsigned k = 0, bits = 0;
    while (count--) {
        k ^= 1 ^ (input & 1);
        bits = (bits << 1) | k;
        input >>= 1;
    }
    return bits;
}
