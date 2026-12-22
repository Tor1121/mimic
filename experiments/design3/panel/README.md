# A USB report on an RGB panel

The first chip polls an addressed full-speed USB interrupt endpoint.
It starts the Ethernet preamble during the ACK. Only the level on the
positive Ethernet line crosses to the second chip. That chip continuously
shifts 64 columns and latches pairs of rows for a 64 × 32 display. A
valid frame can replace the image once per complete scan. There are no
host transactions during the transfer. Both chips run at 48 MHz.

These are digital pin simulations. A physical system also needs a
compatible USB connection, an Ethernet line interface with the right
slicing and isolation, and suitable level conversion, blanking during
power-up and power for the panel. A logic output cannot drive a cable
or power an LED matrix directly. The 1/16-scan mapping assumes a plain
shift-register panel. There is no intensity modulation.

## What to look for

Eight bytes represent a centred 8 × 8 glyph, one byte per row, left
pixel in the low bit. Each bit occupies four columns by four rows.
Green is the glyph. In the top half a blue copy of the lower half
appears wherever the foreground is transparent. Read just the green
channel to recover all eight bytes. Also compare every colour to
detect an opaque black pixel covering the blue layer.

| Machine on the second chip | Instructions | Job |
| --- | ---: | --- |
| 0 | 32 | Extract two words from the fixed-length frame. Test the Ethernet FCS and length before publishing either. |
| 1 | 21 | Wait for both words at scan start. Forward the top half. Drive green below and blue above, or black on both. |
| 2 | 13 | Outrank machine 1 on the top bank. OUT PINS, 1 writes green for one and releases for zero. |
| 3 | 21 | Strobe 64 columns, blank, change row, latch, unblank and repeat. |

The presentation depends on all three controls. SM2 selects bit 0
of the shifted data. It outputs first, two clocks before SM1 writes
over both banks. **Sticky** keeps an opaque write in front during
that later write. **Inline** clears the claim as soon as the next
bit is zero. The enable selector indexes the data, not a physical
pin. The negative control selects bit 1 outside the one-bit field.

Only 87 instructions and two FIFO links are required on the receiving
chip. Each of the two drawing machines retains its own 32-bit word.
A TX level below two on machine 1 skips the update altogether. It
cannot take the first word of an incomplete pair. A word arriving
just after that check waits for the following scan. Requests faster
than one tile per scan can back up and lose Ethernet frames. This is
a private demonstration using a fixed body layout. There is no
address filtering, IP or UDP validation in the panel program.
Use the [checked receiver](../overlap) when those checks are required.

## Pin mapping

| GPIO | Panel | Purpose |
| --- | --- | --- |
| 0, 1, 2 | B2, G2, R2 | Lower bank |
| 3, 4, 5 | G1, B1, R1 | Upper bank |
| 6 | Separate input | Sliced Ethernet receive level |
| 8, 9, 10 | CLK, LAT, OE | Rising clock, positive latch and active-low output enable |
| 14, 15, 12, 13 | A, B, C, D | Interleaved scan order 0, 4, 8, 12, 1, 5, …, 15 |

GPIO7 is unused. The SPI MISO output retains its ordinary assignment.
The chip shifts the next row while displaying the previous pair.
Each row takes 546 core clocks plus two more per complete scan.
The period is 8,738 clocks or 182.04 µs. The burst pixel clock is
6 MHz. LAT stays high four core clocks, with OE inactive from six
clocks before its rising edge until three after its falling edge.
The first shift is blanked. No fabricated or optical timing is inferred.

## Run

Stage a D2 worktree with the [instructions here](../README.md),
build its replay simulator and put the pinned SDK assembler in PIOASM.
The tests also need the usual Python test environment.

```sh
lab="$PWD/experiments/design3"
root="$PWD"
trial="$PWD/../design3-trial"
export PYTHONPATH="$trial/sw:$trial/sw/tests:$trial/verif/replay:$lab/overlap:$lab/report:$lab/link:$lab/panel:$root"
export REPLAY_SIM="$trial/verif/replay/obj_dir/Vreplay_top"
python3 -B -m pytest -s -p recorder "$lab/panel/check_display.py"
```

[The single-report tests](replay.tsv) include two simulated chips
per transfer. On 7fc3ff018000a601, zero pixels differed with both
controls, 320 with neither, 320 with only inline, 16 with only
sticky, and 320 with a wrong selector. No image appeared after
a USB CRC error, a flipped Ethernet symbol or an interrupted frame.
Four different reports produced four different images after an
identical setup. All 10 checks passed on 24 simulated chip instances
over 271,439 clocks, including programming. The assembly check itself
uses no chip. The [decoder](panel_decode.py) sees pad levels and
directions only.

## Watch repeated polls

```sh
python3 -B "$lab/panel/stream.py" --live
PANEL_CAPTURE=/tmp/five-polls.json python3 -B -m pytest -q -p recorder \
    "$lab/panel/check_display.py" -k series
cmp /tmp/five-polls.json "$lab/panel/pins.json"
```

The source uses the [repaired SOF profile](../report). Select three
different nonzero tiles at the prompt. The source does not receive
the bytes through its SPI port. With the default choices, [this
capture](pins.json) contains all 262,140 post-setup core clocks per
chip. The two RTL replays checked 526,749 clocks including setup.

| USB frame | Event | ACK and Ethernet simultaneously | Tile visible |
| ---: | --- | ---: | --- |
| 2,046 | First DATA0 | 65 clocks | First at scan 6 |
| 2,047 | Same DATA0, sender missed ACK | ACK only | First |
| 0 | Fresh DATA1, one symbol reversed on link | 65 clocks | First |
| 1 | No USB reply | Neither | First |
| 2 | Fresh DATA0 | 65 clocks | Last at scan 28 |

Counting starts at scan zero. All intervals are half-open. In the
third row the Ethernet source transmits a correct frame. The link
inverts both halves of one Manchester symbol without updating the
FCS. This tests a nonzero image surviving damage. Of 30 full scans
and 30,720 rising column edges, no scan mixed two different tiles.
USB, Ethernet and scanning overlap. On the sender, CRC16 verification
precedes Ethernet generation. On the receiver, FCS must succeed
before either word is published. A lost network frame does not roll
back a USB ACK. There is no end-to-end retransmission.

The three base64 strings in the capture are zlib compressed.
The source records are consecutive little-endian `<BBH` samples of
pad input, output enable and output latch immediately **before** each
edge. The link is one byte per TD+ level after any injected damage.
It supplies both receive samples in the zero phase-offset case. The
panel records are `<HB`, output latch then direction **after** the
receiver edge. These samples are checked against RTL at each clock.
They are not scope traces from physical hardware.
