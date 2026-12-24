# Reply deadlines at 48 MHz

**E1 and C2 each passed all 26 cases.** The reference model and RTL
agreed for 820 instances over 4,392,322 clocks per circuit. Each used
its default settings. The host is idle from the start of each message through
the reply. Each row below is a separate program. The number of
unused machines does not describe the other shared resources.

| Link | Program | First ACK edge, clocks | Clocks left at latest start | Free machines |
| --- | --- | ---: | ---: | ---: |
| USB | Full driver | 91–98 | 110 | 0 |
| USB | CRC and line coder | 71–74 | 134 | 3 |
| USB | CRC off | 75–78 | 130 | 2 |
| USB | Line coder off | 82–85 | 123 | 3 |
| CAN | CRC and line coder | 1–7 | 28 | 3 |
| CAN | CRC off | 1–7 | 28 | 2 |
| CAN | Line coder off | 2–3 | 32 | 3 |

Measure USB from the end of the data packet, with an allowed range
of 64–208 clocks. Measure CAN from the start of the ACK slot
through the peer's sample 35 clocks into that slot. For each program
the test shifts the incoming message by one clock over every start
phase of one bit. It checks an ordinary message, a message with
extra stuffed bits, and silence after a bad check bit. Four USB
tests also check silence at the wrong device address.

| Group | Tests | Instances | Clocks |
| --- | ---: | ---: | ---: |
| CAN, 48 phases | 9 | 432 | 2,028,696 |
| USB, 32 phases | 12 | 384 | 2,339,712 |
| USB, other address | 4 | 4 | 23,914 |
| Published numbers | 1 | 0 | 0 |

The [E1](deadlines-e1.json) and [C2](deadlines-c2.json) receipts
identify different compiled simulators. Both produced byte-identical
[case records](deadlines.tsv) using the unedited test and description at
`2a397131`. The timing ranges are checked by that test. The TSV records
which model and RTL runs agreed and how many clocks ran. It does
not contain a per-edge waveform. The first ACK edge does not imply
the chip could complete other transactions on the same resources.
These are digital simulations at one nominal rate. For the separate
two-link workload see [USB and Ethernet together](../bridge).

## Reproduce

Use a full checkout containing both the reference commit and
the original staged chip history. From `experiments/design3`, set
`work` to a new absolute directory. The replay needs Python 3.11
or newer, pytest, Verilator and a C++ compiler.

```sh
set -eu
mkdir "$work"
for variant in e1 c2
do
    chip="$work/$variant"
    run="$work/run-$variant"
    python3 -B stage.py --variant "$variant" "$chip"
    make -C "$chip/verif/replay"
    python3 -B additions/deadlines.py "$variant" "$chip" "$run"
    python3 -B additions/deadlines.py "$variant" "$chip" "$run" --check
    cmp "$run/recorder.tsv" additions/deadlines.tsv
done
python3 -B -m pytest -q additions/check_deadlines.py
```

The runner builds a disposable copy, verifies the file identities
and checks that the simulator is newer than its source. Set
`TEST_PY` to use a PyPy interpreter with pytest. A rebuilt executable
may have a different digest. The saved receipt for that particular
run must agree with its raw files.
