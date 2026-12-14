# LFAST at 5 Mbit/s

**Speaks part of it.** The part is low-speed framing on the logic side
of the line driver, demonstrated with one-byte interface control (ICLC)
messages. The pinned decoder read three seeded commands from a Mimic
pad, including all 99 bits. Two changes to the program each failed the
comparison. The header assignment is an assumption. I cannot establish
device interoperability from this note.

## What the note specifies

I used [AN5134, Rev. 0, May 2015](https://www.nxp.com/docs/en/application-note/AN5134.pdf)
alone for the protocol. Section 2 and Figure 2 give sync `1010 1000 0100
1011`, an eight-bit header, payload and one high stop bit. SIPI owns the
CRC inside a SIPI payload. LFAST adds none. Table 8 gives 5 MHz at low
speed, with a 10 or 20 MHz reference. I used the printed sync order,
MSB first throughout, one bit per low-speed cycle, low idle and a gap of
37 chip clocks between queued frames. The note does not give a complete
waveform, idle rule or gap.

I took the one-byte control payloads from Table 12, steps 9, 14, 20,
24 and 27. Step 24 says 80h in the operation and 10h in the bits column.
I used 80h for switching the slave transmitter and 10h for its receiver,
as confirmed by Table 13 steps 15 and 16. These are individual frame
tests. Sending the speed commands does not switch this implementation
to high speed.

**Header uncertainty.** Figure 2 refers header values to device manuals.
The driver accepts the raw byte. I first tried zero, then 0x01, using
sigrok as a black box. Both give `8 bit` and `Interface Control / PING`.
With zero, only 0x80 of the five isolated frames gave a complete command
annotation here. With 0x01 (reported CTS 1), all five did, so that is
the test fixture. This choice was informed by the judge. It is not a
header encoding specified in AN5134. The driver also transmits 0x00
unchanged in the pad test. I read no decoder source or other implementation.

## Program and host

| Program | Machine | Instructions | Job |
| --- | --- | ---: | --- |
| lfast_tx | 0 | 6 | Send a batch on pad 12 |
| lfast_listen | 1 | 14 | Sample one-byte controls and recognize ping |
| lfast_reply | 2 | 9 | Answer on pad 13 on IRQ 0 |
| lfast_refclk | 3 | 2 | Supply 20 MHz on pad 14 |

Sending alone takes one machine. All four run together in the loopback
test. At 40 MHz and divider 1, OUT and JMP with six delay clocks take
eight clocks per bit (200 ns). The stop SET takes eight more clocks.
A control frame lasts 264 clocks. The 32-clock idle SET, PULL and
four-clock count load give 301 clocks between starts.

`LfastTx.send` writes a batch to the store starting at zero and starts
STREAM_TX. Each control costs three 16-bit words (31, sync, header with
payload). The length counts bits before stop minus one. Autopull at 16
uses the upper copy of each duplicated stream word. An explicit PULL
discards any unused last byte or keeps an already refilled count. The
host can stay silent through the whole burst. No lookup, addressed
writes by a machine, PIN_MATCH, four-line host transfers, CRC unit or
line coder. The seeded test uses the SPI model at clk/8.

Figure 2 also gives 4, 8, 12 and 36-byte payloads including SIPI fields.
The test checks serialization of opaque bytes at each size to the clock.
It makes no claim for their channel headers, SIPI semantics or CRC.

## What sigrok printed

The seed 0x5134 drew 02, 80, 00 without replacement. Each frame gave
`Sync OK`, `8 bit`, `Interface Control / PING`, `1`, the command below
and `LVDS sleep mode request`. That last annotation is how the decoder
labels the high bit AN5134 calls stop. I kept the specified high bit.
The separate five-command test includes the other two rows.

| Byte (hex) | Command annotation |
| --- | --- |
| 02 | Slave interface clock multiplier start |
| 80 | Use 320 MBaud for S->M |
| 00 | PING |
| 31 | Enable slave interface transmitter |
| 10 | Use 320 MBaud for M->S |

The test gives sigrok the whole `Sim.wave(12)` at 40 MS/s, including
idle. It also checks each clock against a separate construction from
the fields. Both faulty programs still produced `Sync OK`. Driving stop
low gave `No LVDS sleep mode request` and then `Wrong Sync Value: 5096`.
Ending after the header gave `82` in place of the first command and later
`Wrong Sync Value: 84B0`. Both failed the pad check too.

## Answering and limits

I tried automatic ping response (Table 13 steps 9–12) with the transmitter
already enabled. The listener samples four clocks after detecting a rising
edge and every eight thereafter. It checks stop and compares the entire
32-bit request. It pushes candidates without blocking, so a full four-word
RX FIFO loses records but cannot delay the reply. The host filters sync.
This assumes a quiet start and shared frequency. There is no multiphase
clock recovery, general frame parser or initialization state machine.

The note gives the trigger but leaves the response bytes unclear.
`PingSlave` takes a caller-supplied reply. I used the same header and
zero byte. With loopback, 31, 00, 02, 00 triggered exactly two replies,
both read as `PING` on pad 13, starting seven clocks after each ping
ended. Separate input stimuli tested bad sync, another header and a
low stop before a good ping. This demonstrates conditional replies,
without establishing the real slave's response encoding.

A board needs LVDS drivers and receivers and a common frequency source.
The model tests digital levels. A 40 MHz pad can change only once in
25 ns. The 320 Mbit/s mode needs eight arbitrary bits in that time on
one lane. It would need a faster serializer, corresponding receive
hardware and clocking. More program space cannot make that rate.
Device documentation would be needed to settle the remaining fields.

## Reproduction

From the repository root with pytest and sigrok-cli installed, set
SIGROKDECODE_DIR to the unmodified pinned decoder tree. I used
sigrok-cli 0.7.2 and libsigrokdecode runtime 0.5.3.

```sh
rev=71f451443029322d57376214c330b518efd84f88
tmp=$(mktemp -d)
curl -fsSL "https://codeload.github.com/sigrokproject/libsigrokdecode/tar.gz/$rev" | tar -xz -C "$tmp"
export SIGROKDECODE_DIR="$tmp/libsigrokdecode-$rev/decoders"
python3 -m pytest -q verif/heldout/runs3/lfast/test_lfast.py sw/tests/test_heldout_3.py
```

17 passed, including seven cases in this run. The repository's
`test_matches_pioasm` comparison also passed for all four programs.
Elapsed time was about six and a half minutes from checkout (06:07:39 UTC on
2026-12-14) through verification and writing, excluding environment startup.
