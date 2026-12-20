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

## Which word reaches each destination?

[The data check](data.v) starts the controller at reset. A host picks
a length of 36 to 763 words, loads that many 16-bit words at the end
of memory, writes the command word to machine 3, sets up the receive
and transmit streams, then starts both machines in one write. There
can be any number of idle clocks between host writes. After the start,
the host can read the flags or either program counter at any rate.

The proof checks the controller's decisions against two independent
address counters and a saved word in each direction. It compares
every bit of the data at both interfaces. It includes the extra memory
read that keeps the host's copy of address zero current after a receive
write. A [second run](data.json) uses the other version of the chip's
register definitions. The controller itself is the same.

Use a new directory for each source tree. Set `chip` as above.

```sh
cp experiments/design2/arrivals/stream/data.{sby,v} "$work"
ln -s "$chip/src" "$work/src"
cd "$work" || exit 1
for task in correct cross half sample
do
  sby -f data.sby "$task" || exit 1
done
```

The first task proves the assertions by induction. The second reaches
five examples, including a saved transmit word still waiting when
the reply to a read for the host arrives. The last two tasks must
fail. One selects the low half of a received word. The other expects
the host's new value in place of the saved word.

The proof leaves the status of both queues free. A host that occupies
the bus forever can stop transfers. The proof checks each transfer
that does happen. It does not require that one occurs. The memory
response is an arbitrary 16-bit value on every clock. The proof
starts at that interface and does not check the SRAM's contents.
