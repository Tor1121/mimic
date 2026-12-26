"""Independent bus scripts and expected reads from registers.md and isa.md.

Each case starts at reset. Allow at least six clocks after each write.
"""
BANK, PTR, DATA, PAGE, TX, RX = 0x66, 27, 28, 29, 30, 31
FORCE, EXT, FIFO = 0x24, 0x28, 0x26
seed = [(BANK, 1), (PTR, 21), (DATA, 0xabcd), (DATA, 0x1234),
        (BANK, 0), (PTR, 21), (DATA, 0x5678), (PTR, 21)]
ask = [(FORCE, 0xe035), (FORCE, 0xa0c1), (FORCE, 0x8020)]  # x=21, ISR=X, push
crc = [(0x14, 0x80050000), (0x16, 0x10210000), (0x18, 0), (0x63, 2)]
for base in (32, 48):
    crc += [(base+8, 4096), (base+5, 3 << 26 | 24 << 5),
            (base+4, 0xe001 if base == 32 else 0xe005),
            (base+4, 0xe021), (base+4, 0x4021)]

# Reads are (address, mask, expected).
cases = {
    'wide_peek': (seed + [(BANK, 2), (EXT, 1 << 31), (TX, 0x88170015),
                          (FORCE, 0x80a1)], [(44, -1, 0x1234abcd), (3, 15, 1)]),
    'lookup_bank_lock': (seed + [(BANK, 4), (RX, 0xc0000000), (BANK, 1)]
                         + ask + [(FORCE, 0x80a0)],
                         [(BANK, 15, 5), (44, -1, 0xabcdabcd)]),
    'byte_lookup': (seed + [(BANK, 4), (RX, 0xc8000000), (FIFO, 43),
                            (FORCE, 0x80a0), (FORCE, 0xa0c7), (FORCE, 0x8020),
                            (FORCE, 0x80a0)], [(44, -1, 0xab)]),
    'address_refetch': (seed + [(BANK, 5), (RX, 0xc4000000), (FIFO, 0x04150013),
                                (FORCE, 0x80a0), (FORCE, 0xa0c7), (FORCE, 0x8020)],
                         [(DATA, 65535, 19)]),
    'rx_top': (seed + [(EXT, 1024), (RX, 0x80160015), (FIFO, 0xfeed1234),
                       (FORCE, 0x80a0), (FORCE, 0xa0c7), (FORCE, 0x8020)],
               [(DATA, 65535, 0xfeed)]),
    'page_bank_lock': ([(BANK, 9), (PTR, 0)] + [(DATA, 0xe027)]*32 +
                       [(PAGE, 0), (BANK, 0)], [(BANK, 15, 8), (PAGE, 1, 1)]),
    'link_peek': ([(56, 0x80000800)] + ask + [(52, 0x80a1)],
                  [(60, -1, 21), (3, 0xff0, 256)]),
    'irq_status': ([(EXT, 0x8000), (5, 16), (FORCE, 0xa025)], [(41, -1, 0xffffffff)]),
    'both_matches': ([(0x60, 65536), (0x67, 131072)], [(13, 0x44000000, 0x44000000)]),
    'dual_polynomial': (crc, [(25, -1, 0x80050000), (100, -1, 0x10210000)]),
}
