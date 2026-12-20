# When can a receive reuse a transmit address?

The store can send and receive one full Ethernet frame each, even
though there is room for only one at a time. The sender must start
on time. If the host arms the receiver first and then goes away, the
receiver can destroy data the sender still needs.

## Conditions

Use the [paced sender](../paced48) and [tracking receiver](../arrivals)
at 48 MHz, after reset. Disable link pulses. Use 16-bit stream entries.
Place 36 to 763 outgoing words at the end of the 1,024-word store.
The receive stream starts at zero and has room for 761 words. Set up
the streams before starting either machine's transfer.

1. Put the bit count minus one into machine 3's empty transmit queue.
   Give the machine at least three clocks to take it.
2. Set up receive, then transmit. Leave the bus idle for at least
   twelve clocks after the transmit command so two words can arrive.
3. Start both with **one write** to interrupt flags 4 and 5.
4. During transfer, poll only the interrupts and the two program
   counters. Leave at least three other clocks between status reads.
   There are no other memory users or commands in this check.

## Where the margin comes from

[The program proof](../arrivals/stream) bounds the number of pushes
and checks the order of reads and writes. [The receiver proof](../arrivals)
lets the input change arbitrarily. If it delivers B bits in C clocks,
then 47 B ≤ 10 C + 101. The receiver can make two extra pushes for
the partial word and checksum result. To reach address 760 it needs
at least 759 × 16 = 12,144 bits. Even this fast receiver needs
at least **57,067 clocks**.

The largest send starts at 261. Address 760 is its 500th word.
The [sender proof](spacing.v) gives the first read of data from the
queue at clocks 8 to 31 after the start write. The second follows
82 clocks later. Every later gap is 76 or 77 clocks. The last possible
time for the 500th word is 31 + 82 + 498 × 77 = **38,459 clocks**.
The memory must have supplied the word by then.

[The enumeration](windows.py) checks all 125,250 combinations of word
count and shared address. [The integer inequalities](overlap.smt2)
ask a solver to find a smaller gap. Both give the same lower bound
of 18,608 clocks. Equality is possible under these inequalities.
I did not establish that a frame on a wire can attain equality.

## Why the sender can count on the queue

- [While parked](park.v), the sender takes an offered bit count within
  three clocks. It holds that value until launch even with arbitrary
  later queue data, pin levels and other interrupt flags.
- [With the store and the actual transmit queue](supply.v), at least
  two payload words have arrived by launch. The queue stays nonempty
  until all the payload has been taken. This check lets the sender
  request a word every seven clocks. It uses the arrival and polling
  rules from the earlier [store proof](../arrivals/stream/drain.v).
- [Reading a program counter](poll.py) costs the store the same slot
  as reading interrupt status. All 236 next state bits and every
  memory signal agree for any previous state. Each address can return
  a different value. Reading the store data instead breaks the check.
- [The timing check](spacing.v) observes the FIFO pops of the two
  real state machines in the [sender proof](../paced48/formal/pace_check.v).
  The launch time, count and data stay free. A separate
  [example](example.v) uses two launch phases and enough bits to hit
  all five timing limits. Asking for at least 77 clocks between
  steady reads fails.

These are separate checks of the circuits and a calculation combining
their bounds. They do not prove all the wiring between the blocks,
the contents of memory, the host program or the external bus.

## Reproduce

Start in the repository root. Use an empty absolute path `work`
for each chip. Set `chip` to the absolute path of the frozen chip
or the [two-feature checkout](../README.md).

```sh
lab="$PWD/experiments/design2"
folder="$lab/schedule"
p="$lab/paced48"
cp "$folder"/*.{v,sby} "$lab/arrivals/stream/drain.v" "$p/formal/pace_check.v" "$work"
ln -s "$chip/src" "$work/src"
cd "$work" || exit 1
PYTHONPATH="$chip/sw:$p" python3 "$p/formal/image.py"
sha256sum image.vh
for job in 'park hold' 'park wait' 'park missing' \
           'supply reserve' 'supply full' 'supply fast' \
           'spacing reads' 'spacing limits' 'spacing late'
do
  set -- $job
  sby -f "$1.sby" "$2" || exit 1
done
PYTHONPATH="$lab" python3 "$folder/poll.py" "$chip/src"
python3 "$folder/windows.py"
z3 "$folder/overlap.smt2"
yices-smt2 --incremental "$folder/overlap.smt2"
```

Check the program hash and proof steps against [the record](results.json).
The `missing`, `fast` and `late` jobs require counterexamples. Each
integer solver should print `unsat`, then `sat` and the same example.
Only the candidate has the 48 MHz tracking receiver. Both designs
have the same sender, FIFO and store controller.
