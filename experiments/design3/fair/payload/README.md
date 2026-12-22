# Checking every page word during contention

The [RTL bench](payload.sv) starts from reset and writes only the core
host port. Four `SET PINS` instructions request different pages together.
The host adds a second request for machine 0 during its first load. In one
case the host writes on the same edge as the sequencer accepts offset 15.
In the other it writes on the first jump's retirement edge. There are no
streams, host retries or further accesses.

The [checker](payload.py) calculates the expected schedule from the
programs and host timing. Clock 0 is just after capture of the four
requests. One row describes the state following that edge, including the
values presented to the next edge. The two host strobes appear in separate
runs at rows 46 and 98, taking effect at clocks 47 and 99.

| Machine | Page | Grant | JMP 0 executes | First instruction changes X |
| ---: | ---: | ---: | ---: | ---: |
| 0 | 31 | 0 | 99 | Remains held |
| 1 | 0 | 99 | 198 | 199 |
| 2 | 9 | 198 | 297 | 298 |
| 3 | 22 | 297 | 396 | 397 |
| 0 | 17 | 396 | 495 | 496 |

Each image starts with `SET X, marker` and loops at `JMP 1`. Its marker is
the page number XOR 11. All 160 words are distinct. The checker compares
the SRAM read address and registered response, accepted data, sequencer
mask and offset, and all 2,048 bits of instruction memory at each sample.
It also checks the hold and pending vectors, page identities, injection of
the forced jump, its evaluation and the resulting PCs and X values. The
first page installed on machine 0 must never execute.

These are RTL observations of a fixed schedule using the core bus, an
inferred synchronous SRAM and divider 1. The test does not exercise SPI,
physical SRAM, asynchronous pins or concurrent writes to the selected
pages. The general host-quiescent bounds are covered [separately](../README.md).

## Reproduce

From the full checkout with the base commit, use Python 3, Icarus
Verilog and a new output directory. For an existing D2 tree, skip the
staging command and pass its path as the first argument to the checker.

```sh
work=$(mktemp -d)
python3 -B experiments/design3/stage.py "$work/chip" --variant d2
python3 -B experiments/design3/fair/payload/payload.py "$work/chip" "$work/result"
```

Each successful case produces a CSV with 32 rows per grant. The read,
acceptance and commit columns count rising edges from clock 0. The raw
logs also include the complete instruction memories and jump signals.

<details>
<summary>All 160 sampled words in grant order</summary>

Hexadecimal values from the D2 latch run with the repeat at clock 47.
Each registered SRAM output matched the bus, the sequencer and the
instruction memory word. Page 31 includes the final SRAM address, 1023.
Page 0 includes address 0.

| Offset | SM0 page 31 | SM1 page 0 | SM2 page 9 | SM3 page 22 | SM0 page 17 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | e034 | e02b | e022 | e03d | e03a |
| 1 | 1f01 | 0001 | 0901 | 1601 | 1101 |
| 2 | 5bfe | 7dde | 4abe | 4f1e | 79be |
| 3 | 7aed | 5ccd | 69ad | 6e0d | 58ad |
| 4 | 59dc | 7bbc | 489c | 4cfc | 779c |
| 5 | 78cb | 5aab | 678b | 6beb | 568b |
| 6 | 57ba | 799a | 467a | 4ada | 757a |
| 7 | 76a9 | 5889 | 6569 | 69c9 | 5469 |
| 8 | 5598 | 7778 | 4458 | 48b8 | 7358 |
| 9 | 7487 | 5667 | 6347 | 67a7 | 5247 |
| 10 | 5376 | 7556 | 4236 | 4696 | 7136 |
| 11 | 7265 | 5445 | 6125 | 6585 | 5025 |
| 12 | 5154 | 7334 | 4014 | 4474 | 6f14 |
| 13 | 7043 | 5223 | 5f03 | 6363 | 4e03 |
| 14 | 4f32 | 7112 | 7df2 | 4252 | 6cf2 |
| 15 | 6e21 | 5001 | 5ce1 | 6141 | 4be1 |
| 16 | 4d10 | 6ef0 | 7bd0 | 4030 | 6ad0 |
| 17 | 6bff | 4ddf | 5abf | 5f1f | 49bf |
| 18 | 4aee | 6cce | 79ae | 7e0e | 68ae |
| 19 | 69dd | 4bbd | 589d | 5cfd | 479d |
| 20 | 48cc | 6aac | 778c | 7bec | 668c |
| 21 | 67bb | 499b | 567b | 5adb | 457b |
| 22 | 46aa | 688a | 756a | 79ca | 646a |
| 23 | 6599 | 4779 | 5459 | 58b9 | 4359 |
| 24 | 4488 | 6668 | 7348 | 77a8 | 6248 |
| 25 | 6377 | 4557 | 5237 | 5697 | 4137 |
| 26 | 4266 | 6446 | 7126 | 7586 | 6026 |
| 27 | 6155 | 4335 | 5015 | 5475 | 7f15 |
| 28 | 4044 | 6224 | 6f04 | 7364 | 5e04 |
| 29 | 5f33 | 4113 | 4df3 | 5253 | 7cf3 |
| 30 | 7e22 | 6002 | 6ce2 | 7142 | 5be2 |
| 31 | 5d11 | 7ef1 | 4bd1 | 5031 | 7ad1 |

</details>

## Design and attempts

1. Start from reset on the D2 core bus. Rank the five-transfer case
   first because a hold-time check alone cannot detect an incorrect
   copy. Let four machines request pages 31, 0, 9 and 22 together.
   Queue page 17 for the already active machine 0. Check every fetch,
   instruction write and jump, including a repeat requested on the
   retirement edge. Compare the complete contents of all four program
   memories on every sampled clock. Use both latch and flip-flop RTL.
2. As a negative control, alter one bit of an unexecuted word in the
   fifth image via the same host write path. Require rejection at that
   word even though the program's observable result would be unchanged.
3. First D2 run, latch configuration, repeat at clock 47. The checker
   expected word 33 on the jump edge at row 98. The observed RTL count
   was correctly 32. Stop the reference count after 32 words. Rechecking
   all 498 saved rows then passed. Also require the damaged trace to
   match a second reference containing exactly that bit flip, through
   the last jump and program marker.
4. Second D2 run. All four clean cases passed. The full 498-row traces
   matched byte for byte between latch and flip-flop models for each
   host timing. The four CSVs were identical, with SHA-256
   `43a54078772c9f1ee9a7bd014911770993e57a96cfad2ed3e5fe03258c6d8d16`.
   Jumps executed at the five clocks in the table. X ended at 26, 11,
   2 and 29 on machines 0 through 3. Machine 0 never wrote page 31's
   marker of 20.
5. Both corruption controls rejected the first bad sample at clock 465.
   Page 17 offset 23 returned `4358` instead of `4359`. Each full
   trace matched the single-bit change through the copy and final
   execution. The two damaged traces also matched byte for byte.
