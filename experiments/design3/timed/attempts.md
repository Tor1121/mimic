# Timed saved-verdict test

## 22 December 2026, 16:50 UTC. Ranked before implementation

1. Run the original three received frames at the package with
   extracted delays. Keep the entire tagged stimulus and all of
   its read masks. Check the exact 243-command digest, every
   standard-cell state output and reset pin, and all 104 memory
   responses. Cost is one Icarus compile and a 99,822-edge timed run
   per corner plus two short detector controls after clean traffic.
   A wrong gate count, missing monitor or changed workload must stop
   the run.
2. Make the timing evidence independently checkable. Reconstruct the
   prepared netlist, SDF, monitor wiring and traffic from raw inputs,
   then recheck the simulator trace, timing readback and every warning.
   Exercise rejection of damaged transcripts and missing paths before
   scheduling the expensive simulation. Keep fast and slow receipts
   separate so route identity can be checked externally.
3. Reproduce with the packaged timing tools. First check flags, VPI
   support and a small known circuit. Avoid a full timed simulation
   here until coordinated with the layout run.

The unmodified source is the archived `experiments/design2` from
`773f7fb7de14f41ede6586c1e976e08766734a80`. The C2 and D2 state
counts are 5,724 and 5,726, both with 2,963 latches. The original
bench counted 5,534 state bits.

## 16:51 UTC. Simulator feature check

A two-inverter circuit exercised the staged VPI reader, a routed wire,
one conditional path and one timing-check block. The packaged Icarus
14 development build `s20260301-174-gc7530dbcc-dirty` accepted
`-gspecify -ginterconnect`. With `-Tmin`, the first cell's rise and
fall delays were 100 and 400 ps and the wire delays were 10 and 40 ps.
With `-Tmax` those four numbers were 300, 600, 30 and 60 ps.
Both runs created the wire path once and emitted the two expected
unsupported-construct warnings at their exact source lines. No change
of simulator was needed.

## 16:54 UTC. Commands and monitor wiring

Ran the inherited generator independently against both staged
software trees. Both produced
`a37ea9fe262b9fa8312361808808a18f9f77c35eb08ce3b210ccd195fb2c134a`,
the archived SHA-256 over the entire stimulus, including all SPI
masks and Ethernet edge times. Used the real C2 40% and D2 50%
netlists with the same escaped-instance replacement as the staged
SDF preparer. This is a monitor preflight without delay annotation.

| Route | Matched Q and reset pairs | Latches | Flip-flops | Clock gates | SRAM |
| --- | ---: | ---: | ---: | ---: | ---: |
| C2 40% | 5,724 | 2,963 | 2,761 | 40 | 1 |
| D2 50% | 5,726 | 2,963 | 2,763 | 40 | 1 |

## 16:58–17:02 UTC. Independent reader controls

Both variants passed a clean fixture and rejected all 21 damaged
copies in `check_timed.py`. The changes covered a comparison mask,
three different monitor ports, a repeated instance, a wrong latch
count, an unexpected cell family, a missing Q pin, a timing check
outside the declared inventory, a duplicated warning, a missing
warning, an unexpected diagnostic, a late control, a missing SRAM
response, a wrong CRC bit, a missing recovery, the old storage count,
an unknown after reset, a missing SRAM output bit, a wrong wire delay
and a wrong cell delay.

The D2 checks took 9.338 CPU seconds, 92.650 elapsed. C2 took
10.114 CPU seconds, 83.822 elapsed. These runs did not invoke the
full circuit simulator. In a separate check the original archived
annotation reader accepted both cell paths, the single wire and both
warning counts in the small real maximum-delay test above. The new
reader also predicted the two source lines, 23 and 33.
