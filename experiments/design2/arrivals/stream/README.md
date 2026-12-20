# How many times can the receiver write?

A full receive needs at most **761 words**. A full-size packet
occupies 759 data words of 16 bits, including its checksum. The program
always pushes one tail word, even when empty, and one checksum verdict.
Those last two can follow a data word in quick succession.

## The program

[The first proof](words.v) uses machine 0 with a single arm command
at an arbitrary time. [The image builder](image.py) records the
configuration used by the shipped driver and assembles the same PIO
file it loads. The test leaves the frame indication, the availability
and value of each bit, and the queue full input free.

Start a counter at 32. Every bit taken from the receiver adds one.
Each push costs 16. The counter cannot go negative. The program takes
at most 12,145 bits including one to detect a frame that is too long.
So the maximum number of pushes is the integer part of
`(12,145 + 32) / 16`. The proof also checks every window of 16 clocks
for a fourth push. The solver reaches three pushes at program addresses
14, 17 and 19. A change to push every eight bits breaks the bound.

## The memory controller

[The second proof](drain.v) starts the controller at reset. It sets up
a receive stream of 761 words followed by a transmit stream of 36 to
763 words ending at the top of memory. Transmit queue space is arbitrary.
A write to the interrupt flags can follow at any time. After that
write the receiver can offer any sequence with the bounds from the
first proof. The host can read the status register once in any
four clocks. I also checked the case where the host stays idle.

| Host traffic | Maximum receive slots used | Clocks to take the head word | Clocks to deliver a transmit word |
| --- | ---: | ---: | ---: |
| Idle | 2 | 3 | 5 |
| At most one status read in four clocks | 3 | 5 | 6 |

These bounds include the clock of the transfer. The transmit guarantee
needs both a word pending and room in the queue throughout the wait.
The solver reached all six limits with the permitted arrival patterns.
The traffic model allows more patterns than a real frame.

Separate counters check the next read and write addresses. Each
transfer advances its own address once. This says nothing about
whether one stream overwrites data that the other still needs. Storage
contents, host timing before the command, page swaps, lookups, direct
memory accesses and multiple commands are outside this check.

## Repeating the proofs

Use the frozen or [staged two-feature chip](../../README.md) at an
absolute path `chip`. Start in the repository root. Use an empty
directory `work` for each run.

```sh
folder="$PWD/experiments/design2/arrivals/stream"
cp "$folder"/*.{v,sby,py} "$work"
ln -s "$chip/src" "$work/src"
cd "$work"
PYTHONPATH="$chip/sw" python3 image.py
for task in rate tail short
do
  sby -f words.sby "$task" || exit 1
done
for task in stream reads waits peak busy
do
  sby -f drain.sby "$task" || exit 1
done
```

The two negative checks, `short` and `busy`, require a counterexample.
The [record](results.json) identifies the exact source files used.
