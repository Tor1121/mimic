| Code | Result | Program | Instructions | Article → pad (µs, = means same) |
|---|---|---|---:|---|
| A1TVBOX | Read | ir_symbol | 15 | burst/space 250/150 =, start 250/300/250 = |
| APPLE | Unread | ir_symbol | 15 | 9000/4500, 560/560,1690 = |
| ACP24 | Unread | ir_symbol | 15 | 390/950, 390/950,13000 = |
| B&O | Read | ir_symbol | 15 | 200 bursts, start spaces 2925 2925 15425 2925, data 2925/9175, same bit 6050, trailer 12300 = |
| BOSE | Read | ir_symbol | 15 | 1060/1425 =, 550/437,1425 → 550/435,1425 |
| DENON | Unread | ir_symbol | 15 | no leader, 310/745,1780, gap 65000 = |
| FAN | Unread | ir_symbol | 15 | start and 1 1280/380, 0 380/1280 = |
| FDC | Read | ir_symbol | 15 | 2085/966 → 2085/965, 300/220,715 = |
| GRUNDIG | Read | ir_symbol | 15 | 528/2639 → 530/2640, half 528 → 530, gaps 19968/117760 → 19970/117760 |
| NOKIA | Read | ir_symbol | 15 | 528/2639 → 530/2640, half 528 → 530, gaps 19968/117760 → 19970/117760 |
| IR60 (SDA2008) | Read, odd commands | ir_symbol | 15 | 528/2639 → 530/2640, half 528 → 530, gap 22000 = |
| JVC | Read again | ir_pdist | 13 | 9000/4500 → 8960/4480, 560/560,1690 → 560/560,1680 |
| KASEIKYO | Cannot write | — | — | “4 parity bits” and “8 parity bits” lack calculation rules |
| KATHREIN | Unread | ir_symbol | 15 | 210/6218 → 210/6220, 210/1400,3000 = |
| LEGO | Cannot write | — | — | “12 command bits + 4 crc bits” gives no CRC rule |
| LGAIR | Read | ir_symbol | 15 | 9000/4500, 560/560,1690 = |
| MATSUSHITA | Read again | ir_pdist | 13 | 3488/3488 → 3490/3485–3490, 872/872,2616 → 870–875/870–875,2615–2620 |
| MITSU_HEAVY | Cannot write | — | — | “similar timing to Panasonic video projector” gives neither a frame layout nor specific times |
| NEC16 | Read | ir_symbol | 15 | 9000/4500, 560/560,1690, sync 560/4500 = |
| NEC42 | Read again | ir_pdist | 13 | 9000/4500 → 8960/4480, 560/560,1690 → 560/560,1680 |
| MERLIN | Unread | ir_symbol | 15 | half 210, joined 420 = |
| NEC | Read again | ir_pdist | 13 | 9000/4500 → 8960/4480, 560/560,1690 → 560/560,1680 |
| NETBOX | Unread | ir_symbol | 15 | 2400/800, bit 800 = |
| Nikon | Read | ir_symbol | 15 | 2200/27100, 500/1500,3500 = |
| NUBERT | Read | ir_symbol | 15 | start and 1 1340/340, 0 500/1300, stop 500, gap 35000 = |
| ORTEK | Cannot write | — | — | “2 special bits” and “4 special bits” lack values for the press and “2 additional frames with special bits set” |
| PANASONIC | Unread | ir_symbol | 15 | 3600/1600 =, 565/316,1140 → 565/315,1140 |
| PENTAX | Unread | ir_symbol | 15 | 2200/27100, 1000/1000,3000 =. Scope estimate 13000/3000 also tried |
| RC5 | Read again | ir_biphase | 9 | half 889 → 885–890 |
| RC6A | Read, one customer | ir_symbol | 15 | 2666/889 → 2665/890, halves 444/889 → 445/890, end 2666 → 2665 |
| RC6 | Read again | ir_rc6 | 20 | 2666/889 → 2665/885, halves 444/889 → 440–445/885–890 |
| RCCAR | Read | ir_symbol | 15 | 2000/2000, 600/900,450 = |
| RCII | Unread | ir_symbol | 15 | 512/2560 → 510/2560, start 1024 → 1025, half 512 → 510 |
| RECS80 | Read | ir_symbol | 15 | 158/7432 → 160/7430, 158/4902,7432 → 160/4900,7430 |
| RECS80EXT | Unread | ir_symbol | 15 | twice 158/3637 → 160/3635, 158/4902,7432 → 160/4900,7430 |
| RCMM | Read, RCMM32 | ir_symbol | 15 | 500/220, 230/220,380,550,720 = |
| ROOMBA | Unread | ir_symbol | 15 | start and 1 2790/930, 0 930/2790, repeat gap 18000 = |
| S100 | Unread | ir_symbol | 15 | half 889 → 890, joined 1778 → 1780 |
| SAMSUNG32 | Read again | ir_pdist | 13 | 4500/4500 → 4400/4400, 550/550,1650 = |
| SAMSUNG48 | Read again | ir_pdist | 13 | 4500/4500 → 4400/4400, 550/550,1650 =, repeat gap ≈5000 → 4950 |
| SAMSUNG | Read | ir_symbol | 15 | 4500/4500, 550/550,1650, sync 550/4500 = |
| RUWIDO | Unread | ir_symbol | 15 | start 275/275, half 275, joined 550 = |
| SIEMENS | Unread | ir_symbol | 15 | start 275/275, half 275, joined 550 = |
| SIRCS | Read again | ir_pwidth | 9 | 2400/600, 600/600 and 1200/600 =, gap ≈25000 → 24900 |
| SPEAKER | Read again | ir_pdwidth | 8 | 440/1250 → 420/1270, 1250/440 → 1265/425, gap ≈38000 → 39295 |
| TECHNICS | Read again | ir_pdist | 13 | 3488/3488 → 3485–3490 each, 872/872,2616 → 870–875/870–875,2615–2620 |
| TELEFUNKEN | Read | ir_symbol | 15 | 600/1500, 600/600,1500 = |
| THOMSON | Read | ir_symbol | 15 | no leader, 550/2000,4500 = |
| VINCENT | Read again | ir_pdist | 13 | 2500/4600 → 2475/4675, 550/550,1540 → 550/550,1650 |

**30 of 49 codes.** The chip speaks part of IRMP. The decoder read 18 new codes and all 12 from the first attempt. It missed or misidentified 15. Four lack enough information to write from the article. No row was left untried apart from those four.

The denominator and order come from [Supported Protocols](https://www.mikrocontroller.net/articles/IRMP_-_english), excluding the separate RF table. Variants share a row. “Unread” means sent according to the reading below, without three correct identifications. A burst is low on pad 2, the output of a receiver module. In a pulse-distance entry, 560/560,1690 means a 560 burst followed by 560 for zero or 1690 for one. A stop burst uses the data burst length unless stated otherwise.

The test measures continuous levels between edges. Adjacent equal levels add, including the final space before a gap. The table gives their components, which cannot be measured separately where they join. Initial and final idle are excluded. For the new program the test compares every interior run with the unrounded symbol list to within 5 µs. It also checks the five retries against separate limits. For the old programs I measured runs from the original sender at 200 kHz. Their divider approximations remain, particularly VINCENT's long space.

## What changed on the five retries

- **FAN.** The frame row says “0 stop bits” and the paragraph says “no stop bit”, despite a 500 µs stop row. I sent the eleven command bits MSB first without a stop. Of 0x2af, 0x1e5 and 0x36c only the last produced a line, NUBERT 0x1b6, its first ten bits. Repeating after the listed 6.6 ms produced that same single line.
- **PENTAX.** The 38 kHz table has the same long start pause as Nikon, but six MSB-first bits with twice Nikon's zero burst length. The [camera trace in the article](https://www.mikrocontroller.net/wikifiles/0/06/Irmp-pentax.png) has about 3.25 divisions of light then 0.75 dark at 4 ms/div. I also ran that estimate. Both starts gave silence. Even the table start with the only two named commands, 0 and 1, gave silence. The six-bit test exercises frame contents, without claiming camera functions for them.
- **ROOMBA.** I used the full 2790/930 start, seven MSB-first bits, no stop, then the final space plus the article's “3 times after 18ms?” as three extra frames. Three frames total also gave silence.
- **RUWIDO and SIEMENS.** Both start with light then dark. Each one has that phase, opposite RC5. I sent 9+7 and 11+10 bits respectively, MSB first, then the preceding bit inverted. Both gave silence. “Repetition once with repeat bit set (?)” gives no position for such a bit in either complete layout, so I tested the first frame only. The article suggests at least 15 kHz sampling for SIEMENS. The pad capture is 200 kHz. The uncertain 36 kHz carrier and the keyboard's 56 kHz alternative are upstream of this demodulated input.

The article describes compile-time switches. These results do not establish which options the judge enabled or why it missed a frame.

## Other readings and limits

- APPLE does give a layout. I used the device table's 0x0020, then 0xe0 and a command, each LSB first. Taking “11100000” literally in transmission order also yielded ONKYO, with low byte 07. ACP24 uses the printed 70-bit example with just its temperature nibble varied and the printed **13000** µs one space. LGAIR gives the checksum below the examples as “(DataNibble1 + DataNibble2 + DataNibble3 + DataNibble4) & 0x0F”. I used 0x88 and varied temperature in mode zero.
- B&O uses the last start symbol as an initial zero for the repeat rule. DENON uses the practical times, construction bits 00 then the full command inverted. An additional run with the example addresses and theoretical 275/775,1900 times also gave silence. RECS80EXT repeats its one listed start shape twice. PANASONIC sends the printed prefix left to right and the fields LSB first. Reversing that prefix also gave silence. NETBOX uses the Pulse Position diagram's light for zero. S100 uses a zero high command bit, sent inverted. Question marks on bit order remain uncertainties.
- GRUNDIG and NOKIA use the nine-one boundary frames and one data frame, with NOKIA's explicit 8+8 data fields taking precedence over the common nine-bit description. IR60 sends the literal 101111 start sequence. The unrestricted seed produced commands 76, 63, 34 and the decoder returned 77, 63, 34 in decimal. Only the odd-command subset counts. The test retains the mismatch.
- RC6A uses the 31-bit layout with toggle one, the first seeded customer 0x150d, and system bytes below 0x80. The system byte sits above the command in the comparison. Toggle zero gave silence. With three unrestricted customer/system pairs and toggle one, 150d/cd68, 3be1/09e7 and 264a/600f came back as 150d/4d68, 03e1/09e7 and 164a/600f in hex. The claim is for one customer only.
- The test translates three decoder display conventions inferred from output. They preserve all variable bits. FDC press frames put the top two address bits above the displayed command. RCCAR command bits 3–2 form the displayed address, with bits 12, 1–0 and 11–4 in that order forming the command. RCMM32 displays the 16 and 15 bit fields reversed relative to their LSB-first numeric values. The toggle and SAMSUNG ID are zero. These comparisons do not affect the transmitted bits.
- The [first run](../../runs/ir_irmp/REPORT.md) supplies the cases for the twelve earlier codes, including extended NEC, 12-bit SIRCS and RC6 addresses below 0x80. I added the SAMSUNG48 repeat with the listed 5 ms gap to the regression. RC5X is part of RC5.

## Decoder output

Hex address/command pairs in order. The middle column holds the inputs to the driver. The right column transcribes the decoder name and fields, omitting numeric protocol IDs. A dash means no lines. Flags were clear except for repetitions marked R. Run with `-s` for the new cases' full annotation strings.

```
code         sent                           decoder
A1TVBOX      008f/00b4 00e5/00b6 00bb/002a  A1TVBOX 008f/00b4 00e5/00b6 00bb/002a
APPLE        0020/004b 0020/0031 0020/009a  ONKYO 0020/4be0 0020/31e0 0020/9ae0
ACP24        0000/000e 0000/0005 0000/0008  SPEAKER 0000/0000 0000/0000R 0000/0000R
B&O          0000/a071 0000/335b 0000/3c0c  BANG OLU 0000/a071 0000/335b 0000/3c0c
BOSE         0000/00c1 0000/000a 0000/004a  BOSE 0000/00c1 0000/000a 0000/004a
DENON        001b/0330 0011/00c8 001d/00c4  -
FAN          0000/02af 0000/01e5 0000/036c  NUBERT 0000/01b6
FDC          001c/004f 00fb/0003 0072/004c  FDC 001c/004f 003b/0303 0032/014c
GRUNDIG      0000/006b 0000/0090 0000/011c  GRUNDIG 0000/006b 0000/0090 0000/011c
NOKIA        003f/00ef 0080/0004 005f/0043  NOKIA 003f/00ef 0080/0004 005f/0043
IR60         0000/004d 0000/003f 0000/0023  IR60 0000/004d 0000/003f 0000/0023
JVC          000f/00e8 0004/0fcf 0004/053b  JVC 000f/00e8 0004/0fcf 0004/053b
KATHREIN     0005/0064 0005/0051 000e/004c  -
LGAIR        0088/0884 0088/0834 0088/08a4  LGAIR 0088/0884 0088/0834 0088/08a4
MATSUSHITA   0d03/0009 0eab/0024 0ff5/003b  MATSUSH 0d03/0240 0eab/0900 0ff5/0ec0
NEC16        00fc/00d0 00e8/00d1 0094/0035  NEC16 00fc/00d0 00e8/00d1 0094/0035
NEC42        1cb3/00c6 161c/0096 0adb/00ea  NEC42 1cb3/00c6 161c/0096 0adb/00ea
MERLIN       0075/02f6 00cd/0394 00de/0168  -
NEC          ddd3/00d7 e76e/00bf 5f52/004f  NEC ddd3/00d7 e76e/00bf 5f52/004f
NETBOX       0005/1d7e 0005/0729 0005/0311  -
Nikon        0000/0000 0000/0003 0000/0001  NIKON 0000/0000 0000/0003 0000/0001
NUBERT       0000/0278 0000/00eb 0000/0033  NUBERT 0000/0278 0000/00eb 0000/0033
PANASONIC    cf53/7934 9e32/3384 8017/bcf5  -
PENTAX       0000/0037 0000/002f 0000/0035  -
RC5          0013/001c 0013/002e 000d/0022  RC5 0013/001c 0013/002e 000d/0022
RC6A         150d/6f86 150d/192a 150d/695f  RC6A 150d/6f86 150d/192a 150d/695f
RC6          005e/00dd 0031/0074 0014/0013  RC6 005e/00dd 0031/0074 0014/0013
RCCAR        0000/0319 0000/0808 0000/1cf5  RCCAR 0002/0131 0002/0080 0001/05cf
RCII         0000/0194 0000/00a9 0000/0015  GRUNDIG 0000/0053
RECS80       0003/002a 0005/0027 0002/0025  RECS80 0003/002a 0005/0027 0002/0025
RECS80EXT    0005/0011 000d/000a 000a/0003  -
RCMM         683c/20a3 adc2/0899 d4fc/6f60  RCMM32 3c16/6282 43b5/4c88 3f2b/037b
ROOMBA       0000/0056 0000/0074 0000/0046  -
S100         0003/002c 0002/000c 000b/000a  RC5 0003/0016 0002/0006
SAMSUNG32    196a/82d6 e04a/303e 996b/b924  SAMSG32 196a/82d6 e04a/303e 996b/b924
SAMSUNG48    c1d3/baa4 194f/dad1 2d8e/b0b4  SAMSG48 c1d3/baa4 c1d3/baa4R 194f/dad1 194f/dad1R 2d8e/b0b4 2d8e/b0b4R
SAMSUNG      eeaf/002a 463f/00f9 669f/0000  SAMSUNG eeaf/002a 463f/00f9 669f/0000
RUWIDO       00b3/004c 00ca/0022 0051/000a  -
SIEMENS      0350/0289 0350/00df 04ed/01cb  -
SIRCS        001a/0063 0017/000e 000f/0010  SIRCS 0000/0d63 0000/0b8e 0000/0790
SPEAKER      0000/030d 0000/00ef 0000/02ee  SPEAKER 0000/030d 0000/00ef 0000/02ee
TECHNICS     0000/01a0 0000/04b3 0000/0544  TECHNICS 0000/01a0 0000/04b3 0000/0544
TELEFUNKEN   0000/5a5c 0000/4682 0000/0751  TELEFUNKEN 0000/5a5c 0000/4682 0000/0751
THOMSON      000c/002e 0005/006e 0006/0042  THOMSON 000c/002e 0005/006e 0006/0042
VINCENT      5e1f/0084 f781/0006 12a0/00c3  VINCENT 5e1f/0084 f781/0006 12a0/00c3
```

## Program, test and rate

One machine drives one bidirectional pad with a pull-up. The new program takes the first run's phase selection and extends it to two independently timed halves or one continuous level. The host expands fields into symbols, including leaders, stops and gaps. It writes the store sequentially before transmission, then STREAM_TX feeds the FIFO while the host stays silent. The first word selects phase and single or paired operation. The remaining 14 bits count ticks above the eight-tick single or four-tick first phase. A second word counts ticks above seven. A blocked pull after the final high holds idle. The longest three-press test used 433 of 1024 store words. No lookup, machine write to a store address, PIN_MATCH or four-data-line transfer was needed.

A tick is 5 µs. The usual model clock is 200 kHz with divider 1. At a simulated **40 MHz** with divider 200, the judge read A1TVBOX 008f/00b4 at 40 MS/s, 400 µs per bit or **2,500 bits/s**. Among scaled runs RCMM32 can carry two bits in 450 µs for symbol 00, about 4,444 bits/s locally. Neither rate includes inter-press idle. The tests separate unrelated new presses with 40 ms of additional darkness.

I ran sigrok-cli with the decoder directory and unmodified IRMP shared library from libsigrokdecode `71f451443029322d57376214c330b518efd84f88`. The installed CLI lacked libirmp, so I built the shared library from that checkout's shared-library translation unit with GLib and Python headers. I did not read the decoder source. With SIGROKDECODE_DIR and LD_LIBRARY_PATH pointing to that checkout's decoders and the library directory respectively, run from `sw`:

```sh
IR_IRMP_40MHZ=1 python3 -m pytest -qs ../verif/heldout/second/ir_irmp/test_ir_irmp.py
python3 -m pytest -q tests/test_heldout_3.py -k frozen
```

All 51 cases passed across four groups, as did the frozen-chip check. The new seed is the string `20261215 ` followed by the code name. The regression keeps the original seed 20261210. Each counted row requires three distinct results in order and rejection of the same contents with changed PIO. Replacing the first phase's loop with a NOP shortens it to 20 µs. All 18 new negative runs printed nothing. For each old code the test applies the first mutation for its family from the original test. No expected content survived, even disregarding flags. Tests for unread cases check what went wrong and do not add to the count.

Elapsed time was about 11 minutes from opening the article through verification. No missing chip facility was demonstrated. A decoder mismatch alone cannot establish a hardware limit.

## What I did not check

I did not extend the first run's receiver role, drive a carrier or LED, test physical remotes, run RTL, exercise the host over SPI, run every code at 40 MHz, or cover all field values, frame variants and held-key sequences.
