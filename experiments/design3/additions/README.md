# What fits at 48 MHz

See the [48 MHz reply deadlines on E1 and C2](REPLIES.md) for the
acknowledgement margins and [E1 after the last SPI
transaction](DISCONNECT.md) for two separate 40 MHz programs.

**E1, C2 and D2 each passed all 79 new cases.** The 10 wire comparisons
matched 41 simulated chips over 823,248 clocks per implementation.
Another 69 cases checked the stock resource catalogue. No model was
excluded. The 79 recorder rows are identical byte for byte.
Six more fit checks used five simulated chips and 171,350 clocks.
That gives **85 checks, 46 chips and 994,598 clocks per implementation**.

The stock interrupt endpoint and Ethernet ping roles together request
eight machines and two CRC units. A specialized four-machine design
can **serve an IN packet while sending and receiving full Ethernet
frames**. It needs preloaded replies and a common trigger. A separate
program turns fresh USB input into UDP, then brings back a network
reply over USB. In that case only ACK and the Ethernet start overlap.

The two new software tests come from commit
`21c88f7e7f1ed4f8cab09aa5172944507686d4cf`. We extract only
`sw/tests/test_additions.py`, `sw/tests/test_fits.py`, `sw/tools/fits.py`
and the checked text in `docs/what-each-addition-buys.md` into a new
archive of each candidate. None of the four files exists in those
trees. Each chip uses its own model, assembler, examples and drivers.
Their original recorder and replay sources are identical to those in
that commit. These trials leave the new register options clear.

The wire comparisons exercise both sides of the tradeoff through the
host bus. Each model drives its own Verilog simulation under the original
`-p recorder`. A clock matches when driven pins, output enables and
register read results agree. The catalogue cases check counts, verdicts,
the command line and documentation. They create no chip models.

| Paired wire trial | Chips | Clocks per implementation |
| --- | ---: | ---: |
| FIFO links | 3 | 12,224 |
| Streamed send | 3 | 123,209 |
| CRC | 6 | 5,746 |
| Line coding | 6 | 7,192 |
| Pin comparator | 3 | 2,604 |
| DALI timeout | 2 | 9,070 |
| Keyboard watchdog | 4 | 7,022 |
| Program pages | 2 | 52,308 |
| Ethernet receive, matched clocks | 6 | 301,949 |
| Ethernet receive, sender +100 ppm | 6 | 301,924 |

## Which USB and Ethernet jobs fit?

The existing profiles make different promises. The USB interrupt role
describes a device, the paged role is low speed, and the two packet
roles exercise individual packet functions. The Ethernet ping driver
listens and transmits at 40 MHz. The standalone send role reserves space
for a 1,514-byte body and runs at 20 MHz. For a 48 MHz query we use the
original catalogue, unchanged. Each `DOES NOT FIT` verdict applies to
the named drivers. `UNKNOWN` means that a positive result would need
more evidence.

| Stock role names at 48 MHz | Machines | Independent pins | Store words requested | CRC users | Verdict |
| --- | ---: | ---: | ---: | ---: | --- |
| `usb-interrupt ethernet-ping` | 8 | 5 | 832 | 2 | DOES NOT FIT |
| `usb-interrupt ethernet-send` | 5 | 4 | 834 | 2 | DOES NOT FIT |
| `usb-paged ethernet-send` | 4 | 4 | 849 | 2 | DOES NOT FIT |
| `usb-packet-rx usb-packet-tx ethernet-send` | 4 | 6 | 763 | 1 | UNKNOWN |

The first three also clash on line coding, clock profiles, flags and
store addresses. The apparent store totals sum the requests before
checking the addresses. In the third row both roles need the only
transmit stream. The last row counts separate send and receive packet
programs. It establishes neither endpoint behaviour nor timing at 48 MHz.

[The three measured jobs](check48.py) are specialized programs with
their own pin maps. Each uses four machines, one shared CRC register,
both comparison masks on pins 2 and 3, and both store stream directions.
D− and D+ use 2 and 3. Ethernet transmits on 4 and 5. A sliced Ethernet
receive signal, when present, uses pin 6. The launch input counts as a
pin. The register host is separate.

| Measured program | Initial slots, SM0 to SM3 | Largest resident, SM0 to SM3 | Pins | Pages | Store words | Both pairs enabled |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| Independent, short | 21, 29, 32, 31 | 21, 29, 32, 31 | 6 | 0 | 816 | 476 clocks |
| Independent, full | 24, 29, 32, 31 | 24, 29, 32, 31 | 6 | 0 | 1,024 | 476 clocks |
| USB to UDP | 32, 14, 22, 22 | 32, 28, 22, 22 | 5 | 1 | 177 | 70 clocks |
| Variable-ID return | 30, 32, 29, 22 | 30, 32, 32, 22 | 6 | 23 | 901 | 78 clocks |

The full case writes SM0 slots 0–20 and 29–31. Its 24 instructions
span all 32 addresses. The measured jobs are alternatives loaded from
reset. They do not run alongside one another.

* [Independent traffic](../overlap/links.py) uses the chip as a USB
  device. The short case accepts a 65-byte Ethernet frame including
  FCS, sends a **previously prepared** 98-byte reply body and serves
  interrupt IN. All **398 DATA0 drive clocks** fall inside both Ethernet
  bodies. The peer sends ACK and polls again promptly to exercise NAK.
  Those extra 78 drive clocks also overlap. Setup encodes the USB report
  with its CRC16 and supplies the outgoing Ethernet FCS. During traffic
  the CRC unit belongs to Ethernet RX. The register host must supply
  each new report or retry. This test reserves room for a full receive
  and uses just 55 words for the outgoing frame. It needs no overlapping
  store addresses.
* [USB to UDP](../report/relay.py) uses the chip as a USB host. It
  requests eight new bytes, checks the packet and starts the Ethernet
  preamble during the outgoing ACK. While the Ethernet prefix leaves,
  the chip fills 40 tail words of that same frame. Only that short
  part of ACK overlaps Ethernet transmission. There is no Ethernet
  receiver in this configuration. The USB coder stays selected and
  Ethernet uses raw output pairs.
* [The variable-ID turn](../loop/single.py) sends a request containing
  the USB input and delivers an independent reply back over USB OUT.
  USB ACK and Ethernet TX start together within two clocks. Ethernet
  receive waits for TX to end, and USB OUT waits for the reply checks.
  This comparison uses the [saved kernel response](../loop/kernel.json)
  with IPv4 identification `0x5f4a`. It requires the entire transaction,
  including setup and readout, to reproduce the earlier replay digest.
  It does not contact a socket again.

The jobs use a direct register bus and digital interfaces with fixed
peers. The two close IN tokens stress the endpoint within one exchange.
There is no SOF and the second poll is outside a periodic interrupt
schedule. For separate one-millisecond trials see the [USB host](../report)
and [USB device](../overlap#one-interrupt-poll-per-frame) profiles.
These tests cover specific exchanges on a configured endpoint. They
establish no enumeration, arbitrary packet scheduling, board timing
or electrical compliance.

### Register host cost

Setup includes code, configuration and idle time to arm the engines.
The service column counts consecutive clocks without a host request.
Readout includes test assertions, so the delayed control spends seven
fewer reads than the passing case. Every FIFO and store transfer in
the last two columns is already included in setup or readout.

| Job | Setup clocks | Setup writes / reads | Service clocks | Readout writes / reads | Host TX FIFO writes by SM | Host store writes / reads |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| Independent, short | 657 | 254 / 3 | 4,344 | 2 / 47 | 0, 2, 8, 1 | 55 / 33 |
| Independent, full | 2,084 | 967 / 3 | 58,881 | 2 / 773 | 0, 2, 8, 1 | 763 / 759 |
| Delayed control | 2,085 | 968 / 3 | 82,881 | 2 / 766 | 0, 2, 8, 1 | 763 / 759 |
| USB to UDP | 714 | 309 / 1 | 4,032 | 0 / 0 | 2, 0, 1, 2 | 137 / 0 |
| Variable-ID return | 2,280 | 1,084 / 2 | 10,240 | 0 / 3 | 3, 3, 3, 1 | 861 / 0 |

The host never reads an RX FIFO in these trials. For USB to UDP the
machines push 2, 40, 0, 0 words and pop 0, 2, 146, 2 during service.
The return program pushes 20, 11, 40, 0 and pops 3, 21, 14, 166.
Those counts include the changing Ethernet tail and data passed
through the queue links.

## Which stream gets each word first?

The long independent case keeps the same report, address, incoming
Ethernet sender setting of +100 ppm and ±5 ns edge jitter as the short
case. The input bench rounds the chip clock to 20,834 ps. Both Ethernet
bodies now have 1,514 bytes. The sender adds the eight-byte preamble
and delimiter and the four-byte FCS. This uses 763 store words, 261
through 1,023. The receiver reserves words 0 through 760, including
its two final pushes. That leaves **500 words in both reservations**.

Before launch the direct host loads the outgoing bytes and arms both
streams. A single pulse on GPIO7 releases both programs. The chip can
fetch a word before it drives the corresponding symbols. RX may then
overwrite it, even if transmission is still in progress. The comparison
uses the fetch clock. Reload before another full exchange.

With the common launch **every one of the 500 words was free in
time**. Address 261 was fetched at sample −51 during setup and
replaced at 20,452. Its lead of **20,503 clocks** (427.15 μs at
48 MHz) was the smallest. The largest was 21,124 at address 270,
fetched at 20 and replaced at 21,144. TX enabled its pair from
sample 24 up to 58,646 exclusive. SM0 fed 12,144 bits to the CRC
unit between samples 336 and 58,615 inclusive. The USB drive windows
were `[553,951)` and `[1210,1288)`. Every clock is measured from
the first service input, with outputs sampled just before that edge.
The earlier [20,508-clock example](../overlap/README.md) used a
slower Ethernet source (−100 ppm) and faster USB (+500 ppm).

The full and short setups each make 11 writes to TX queues. Two
words configure SM1 to recognize the IN token. PEEK preserves the
first window for another poll. The next eight words give SM2 its
constant NAK and the seven words of this report. SM3 gets the
transmit count. During service SM2 takes seven queue words and SM3
takes 763 for the full frame or 55 for the short one. SM0 makes
761 pushes for the full receive. The host checks a saved bit and reads
only 759 store words for those 1,518 bytes. The upstream example
reads 761 words because it keeps the verdict in the store.

The control bypasses the receive guard with a forced jump during setup
and delays the transmit trigger by 24,000 clocks. There are no host
accesses while the packets move. The monitor observes which incoming
words replace still-needed outgoing data and predicts the **entire**
Manchester burst from that ordering. It checks every driven sample,
including the end pulse, and requires a bad FCS on this control.
The full and delayed cases must have identical USB samples through
both responses.

| Measured on the full frames | Common trigger | Direct override and delayed trigger |
| --- | ---: | ---: |
| Transmit enable interval | `[24,58646)` | `[24023,82645)` |
| Smallest RX write time minus TX fetch time | +20,503 clocks | −3,026 clocks |
| Words overwritten before fetch | 0 | 491 |
| Outgoing bytes changed | 0 | 981 |
| Sent FCS | `ba52150f` | `ba52150f` |
| FCS of observed bytes | `ba52150f` | `10cf88d7` |
| Incoming frame and USB ACK | Good | Good |
| Concurrent USB and Ethernet drive | 476 clocks | 0 clocks |

The direct override added one setup clock, so the measured TX enable
moved by 23,999 service clocks. Prefetch protected words 261–269.
All 491 words from 270 through 760 were too late. One of their
982 bytes happened to match. The worst was word 760, written at
58,632 and fetched at 61,658. None of these trials had a TX fetch
and RX write in the same store clock. The error came from ordering
across clocks. The outgoing frame check stayed unchanged because
its own words sit outside the receive range.

### How the common launch differs from the direct override

In [the shared setup](../overlap/links.py), SM0 runs the staged
`sw/examples/ethernet_store_rx.pio` with the
[CRC verdict saved](../../design2/startup/last_read.py) in OSR bit 0.
SM0 starts at PC31, outside the regular loop, and waits for GPIO7.
It starts with Y zero. Before the trigger, watchdog expiries take
PC29 back to the wait. After the trigger the receiver samples the
armed IRQ5 into Y, then clears IRQ5. The regular watchdog exit now
branches from PC30 to the frame end. SM3 runs
[the sender](../overlap/solo.pio) and also waits for GPIO7. The
[peer](../overlap/traffic.py) holds that pin high on samples 12
through 19. It starts the incoming preamble at 504.7 ns. The two
Ethernet directions need a full-duplex link with a separate receive
input. The chip performs no collision detection on a shared medium.

In [the delayed control](../overlap/check_overlap.py) `capture` uses
`unsafe=True`. It issues SM0 `JMP 0` once over the register bus
before the 24 idle setup clocks. The same input pulse moves to samples
24,012 through 24,019, releasing only SM3. The two transactions have
the same input frames. Both use address 44, endpoint 1 and DATA0
report `00 00 04 00 00 00 00 00`. They use the ordinary
[match and reply programs](../overlap/usb48.pio).

The expected PIO flags are IRQ0 for a token match, IRQ1 for captured
handshake, IRQ2 to expect that handshake, IRQ5 to arm reception, IRQ6
to publish the report and IRQ7 to align the transmit divider. IRQ5
remains high at service entry only for the common launch. The direct
override and the disjoint control consume it during setup. In every
case the host reads the captured handshake from SM2 and checks the
exact ACK. There is no transmit FCS error flag. The peer detects that
error by decoding the outgoing frame.

### Generating a report in time to transmit it

On the two jobs carrying a report, the required order reverses.
The chip must fill each of the 40 changing tail words before the
transmit stream fetches it. The rest of the waveform is loaded ahead
of time. USB to UDP uses one page plus 145 waveform words. Its
40 words at 104–143 led their fetches by **1,507–1,704 clocks**.
The return path uses 23 pages plus 165 waveform words. Its changing
words at 956–995 led by **1,790–1,988 clocks**. These are measured
schedules on a shared single-port store.
An arbitrary delay or a second arrival still requires separate analysis.

Both programs first check the 80 USB data and CRC bits, update the
Ethernet CRC over 128 new bits, then emit its 32 check bits. The relay
uses SM0 for USB and SM1 for Ethernet. The return program uses SM1
and SM2 respectively. The latter then hands the CRC unit to SM0,
which checks the incoming Ethernet frame and produces a fresh USB
CRC16 for the return data.

The [return code](../loop/exchange.pio) expects exactly 512 Ethernet
bits. It waits for a 513th bit and accepts only a timeout. The
observer counts **513 CRC32 input shifts** on SM0 in this good case.
The final shift is `out x, 1 side 0` in `check_reply`. It extracts
the captured CRC verdict at the same edge that disables the unit.
One-bit OUT still sees the previous enable. It cannot alter the
verdict already in OSR. The next CRC phase starts from the USB seed.

### How to read the [three sets of results](evidence.json)

The observer passes each model step to the original implementation and
recorder. It counts host register actions, FIFO pushes and pops, CRC
shifts, page grants and stream addresses. The latter are model
observations. The recorder checks externally visible behaviour every
clock. The [independent audit](../overlap/audit.py) must find the same
read and write order for each shared address in the two full cases.

* Store ranges are half open. One word is 16 bits. Count the union of
  reserved ranges, including every 32-word saved page and both stream
  windows. `loaded` counts initially written instruction slots on SM0
  through SM3. `largest` also includes each machine's largest loaded
  page, excluding unused padding. `sparse_slots` records fixed gaps.
* Each order record holds the required separation, address, fetch sample
  and write sample in that order. Negative samples precede the first
  service clock. Negative separations are violations. The digest covers
  all such records in address order.
* Each CRC phase lists the owner, width, direction, first and last
  active samples and shifted bits. A pause between two bits need not
  change the phase. `flags_high` records only flags observed high.
* Host transfers count direct register operations. Separate FIFO and
  store counters are subsets of those accesses. Service FIFO counts
  describe the programs' own work with the host silent.

## Reproduce

Use Python 3.11 or newer with pytest, Git, Bash, tar and the working
replay build for each [exact staged chip](../README.md). Those stages
populate the Git objects named in [identity.json](../identity.json).
Run from this checkout with `stages` pointing to the parent of the three
existing staged worktrees. The commands use fresh output directories.

```sh
here=experiments/design3/additions
results=$(mktemp -d)
for v in c2 d2 e1; do
    nice -n 10 bash "$here/run.sh" "$v" "$stages/$v" "$results/$v" || exit 1
    for name in recorder.tsv jobs.tsv jobs.jsonl; do
        cmp "$results/c2/$name" "$results/$v/$name" || exit 1
    done
done
python3 -B "$here/receipt.py" pair "$results" --include-e1 \
    --reference "$here/evidence.json" >"$results/evidence.json"
```

Set `TEST_PY` to a PyPy interpreter with pytest to use it for the
upstream files. The smaller job tests run under `python3`. The
[receipt script](receipt.py) checks every input under `src`, `sw` and
`verif/replay` against the expected Git objects, compares the source
beside each simulator to the archive, and records the executable digest.
A rebuild in another directory can have a different executable hash.
Keep the simulator built from the same clean stage. The final command
requires all other fields to match the saved run.

## Attempts

1. Compared both staged trees with the upstream commit and read the
   paired wire tests and the catalogue. The test helper sources and
   `docs/protocols.md` agree. The existing staged suites have five
   extra tests of their own. They stay in the archives but are outside
   this selection.
2. The first shell invocation gave the age test only one operand.
   Its `cmp` checks ran. The separate `find -newer` check found no newer
   source beside either simulator. The reproduction script checks the
   Git blob identities, byte comparisons and both modification times
   directly. The first run used one CPU with priority lowered by ten.
3. Ranked the fit measurements before running them. First measure the
   three-way overlap, then the transmitted report and finally the
   variable-ID return path with its saved socket reply. Use the
   existing pin-level assertions and compare the last replay byte
   for byte by digest. Count read and write operations separately,
   retaining all reserved stream words even on short traffic.
4. Added the full-size pair and delayed control to the plan before
   running the counters. Compare at identical rates to isolate the
   launch policy. Derive the wire data from the observed lifetime of
   every shared word. Save the full case alongside the disjoint case.
5. C2 passed 79 upstream cases in 679.93 seconds of pytest time.
   With interpreter startup the run took 785.34 seconds elapsed,
   188.38 seconds user CPU and 17.86 seconds system CPU on the
   shared machine. The 19 conflict cases put the static suite at
   69 cases. The two receiver rates matched 301,949 and 301,924
   clocks respectively.
6. D2 passed the same cases in 905.28 seconds of pytest time.
   Total elapsed time was 1,055.52 seconds with 182.72 user CPU
   seconds and 18.41 system CPU seconds. Both upstream runs used
   PyPy 7.3.19 with Python 3.11.11 and pytest 8.3.5. Both recorder
   files have SHA-256
   `5ceca3e33c5460c2054bf4e6a29781049ef2e37415c7aa4d4e19d9b8eacc3321`.
7. Used the same archives and original logs for the extra 48 MHz
   phase. Checked input identities before and after. The recipe above
   combines the two phases for a fresh run. C2 passed six more checks,
   five models and 171,350 clocks in 792.23 seconds of pytest time.
   Including startup, it took 852.12 seconds elapsed, 138.50 user CPU
   and 5.12 system CPU. The delayed control passed by producing the
   predicted failure on the wire. The saved response reproduced
   the original 12,523-clock replay digest
   `b2a68ca0b1717e27e4f5976ba4689c582e5bb844c570f4480ab40a3d147198a3`.
8. D2 passed all six in 1,223.56 seconds of pytest time, 1,276.90
   seconds elapsed, 144.08 user CPU and 5.48 system CPU. These
   additional runs used Python 3.11.6 and pytest 9.0.0. Byte
   comparison matched both recorder logs and all nine JSON records,
   including the four catalogue queries. Neither stage skipped a
   model. The 48 MHz recorder log has SHA-256
   `787cdd7246164f8b93f8c8403aeef58206964b1f7fc081a3ab77a5e7c28fc509`.
9. Checked the receipt reader with twelve corrupt copies. It rejected
   a disagreement, a missing row, a duplicate, a wrong pass count,
   an excluded model, incorrect launch flags, a changed USB digest,
   missing overwrites, altered helper and source digests, a variant
   swap and identical simulator digests. A distinct simulator digest
   alone was allowed. Rechecking against the saved evidence passed.
10. E1 passed 79 cases in 960.16 seconds and six more in 623.66.
    Both tables and all nine JSON records matched C2 and D2 byte
    for byte, including the late launch that spoiled 981 bytes.
    The first three-way readback compared Python tuples to JSON
    arrays. Returning lists for those counters matched the saved
    data exactly without a simulator rerun. All three receipts were
    independently reproduced. The reader rejected all 12 damaged
    copies, including changed raw logs with untouched summaries.
