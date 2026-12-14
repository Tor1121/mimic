# Held-out round 3 — ir_rc6

**Speaks it.** The unmodified ir_rc6 decoder recovered the three seeded
RC6 presses, including every bit at a 40 MHz chip clock. It also read the
two RC6A layouts below. A deliberately wrong program produced three
different, decodable messages and failed the same comparison.

The specification was the [RC6 + RC6A table in IRMP – english](https://www.mikrocontroller.net/articles/IRMP_-_english#RC6_+_RC6A).
I used only that table for the protocol. Neither the library source nor
the judge's source was consulted.

## Pads and program

| Program | Default machine | Instructions | Job |
| --- | --- | ---: | --- |
| rc6_tx | 0 | 25 | Drive the active-high envelope on bidirectional pad 0 |
| rc6_carrier | 1 | 3 | Read pad 0 and drive the modulated LED signal on output 12 |
| rc6_rx | 2, optional | 21 | Read a demodulated, active-high input |

Sending takes two machines and 28 instruction words. The test feeds the
driven bidirectional pad back to its input as a board would. Sigrok gets
that pad directly. The test separately checks **every edge on both pads**
to within one chip clock, including the absence of carrier in pauses.
An LED driver and optical link are outside the simulation.

The TX machine shifts left, MSB first. Each press occupies two entries of the
joined TX FIFO. The first word holds left-aligned data. The second holds
the gap count, fixed 1, mode, toggle and data length less one. The machine
takes both before starting the pulse. It can finish even if the host
stops. No store, lookup, addressed write, PIN_MATCH, four-line host
transfer or line coder is used. Ordinary MOV and inverted MOV give the
two halves of a bit, with longer delays for the toggle.

### Timing at 40 MHz

Both machines start together. The LED machine's divider is 277 + 199/256
and the envelope machine's is exactly four times that. Each carrier
period the LED machine samples the envelope one quarter in, after pad
synchronization, then drives low for the last three quarters. I chose
25% duty because the table specifies frequency only.

| Interval | Carrier periods | Mean duration |
| --- | ---: | ---: |
| Start pulse or minimum final pause | 96 | 2666.663 µs |
| Start pause or half toggle | 32 | 888.888 µs |
| Normal half bit | 16 | 444.444 µs |

These are whole carrier cycles nearest the table's microsecond values.
The rate shown is **36,000.056 Hz** carrier and **1,125.002 ordinary
bits/s**. RC6 takes 832 periods plus 96 quiet, or 25.778 ms between
queued presses. No stop bit or automatic repetition is added. The driver
flips the toggle on a new press. An explicit `repeat()` keeps it and
schedules 3,600 periods (about 100 ms) start to start if queued before
the previous frame ends. The repeat test uses `Sim(spi=True)`.

## What sigrok printed

Seed `0x6C6`, restarted for each layout. The shorter runs clock the model
at 576 kHz with integer dividers 4 and 16, keeping the same nominal wire
rate. The fields row says `Synchronisation`, `Startbit`, `Field: n`,
`Toggle: t`, then the two labels below. It sometimes prints that same
four-label header twice. The test permits one identical duplicate and
checks every reported bit as well.

| Format | Sent fields in table order (hex) | Field | Toggle | Address | Data |
| --- | --- | ---: | ---: | --- | --- |
| RC6 | 3C C0 | 0 | 1 | 3C | C0 |
| RC6 | A7 59 | 0 | 0 | A7 | 59 |
| RC6 | CC 92 | 0 | 1 | CC | 92 |
| RC6A | 0F05 C0 A7 | 6 | 1 | 9E0B | 40A7 |
| RC6A | 1656 CC 92 | 6 | 0 | ACAD | 4C92 |
| RC6A | 2161 48 3B | 6 | 1 | C2C2 | 483B |
| Pace | 3C17 1 6024 | 6 | 0 | 3C | 17E024 |
| Pace | A7B8 0 2CAD | 6 | 0 | A7B8 | 2CAD |
| Pace | CC30 1 4942 | 6 | 0 | CC30 | C942 |

For RC6A the first data bit is 1, followed by 14 customer, 8 system
and 8 command bits. Sigrok labels the first 16 bits as Address, so that
includes the high system bit. I read the separate Pace row literally as
16 bits, an ordinary-width toggle and 15 command bits, with the wide
toggle fixed at zero. Sigrok split those 32 bits after 8 or 16 bits.
The test checks the entire sequence irrespective of these label boundaries.

At **40 MS/s**, the three RC6 frames went to the decoder together,
unchanged and at one sample per chip clock. It printed all three headers
but only the final `Address: CC` and `Data: 92`. The bits row was
complete. Grouped by frame, including the decoder's initial 1 for sync,
it read

```
1100010011110011000000
1100001010011101011001
1100011100110010010010
```

The 40 MHz test requires this full bit comparison. The 576 kHz tests
require both rows. The repeat was `Address: 21`, `Data: 43`, toggle 1
twice. Changing just the payload loop from `out y, 1` to `out y, 2`
made sigrok read `68 00`, `3D 00`, `A4 00`. The negative test also
requires these precise corruptions, so a decoder error cannot pass it.

## Receiving and limits

The table defines no answering message. I tried the receiving end with
a separate signal generated from the table's literal microseconds.
The receiver checks two points in the start symbol and samples both
halves of every bit. The host checks complementary levels and the header,
then returns the toggle and unpacked fields. It recovered all nine
presses from that source. A separate loopback test ran all three machines
together with every variable field at its minimum and then its maximum.

Select 16, 31 or 32 data bits in advance and drain the FIFO between
frames. The receiver assumes nominal timing, with no tracking of drift
after the start. I did not test clock tolerance,
noise, or a physical IR front end. No missing chip feature was required
for the tested roles.

## Reproduction

Use sigrok-cli with libsigrokdecode's decoder directory at commit
`71f451443029322d57376214c330b518efd84f88`, as pinned in
`verif/heldout/decoders-71f4514.tsv`. From the repository root run

```sh
export SIGROKDECODE_DIR=/path/to/pinned/libsigrokdecode/decoders
python3 -m pytest -q -s verif/heldout/runs3/ir_rc6/test_ir_rc6.py
```

All 12 protocol tests passed with the repository's Verilog replay plugin
(9 main tests and 3 loopbacks, 3,997,020 clocks in total). The official
pioasm agreed with Mimic on all three programs. The ten checks in
`sw/tests/test_heldout_3.py` also passed. The task took about 10 minutes
including model runs and replay.
