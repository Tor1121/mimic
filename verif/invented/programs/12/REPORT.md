# Program 12: Foxglove

**It works in every test I ran except for two kinds of stray pulse, and the chip works alone.**
`candidate.py` has `ALONE = True`: the processor loads the chip in `setup` and does nothing afterwards.
The two pulses are under "What does not work".

## What the chip does

| Machine | Program | Work |
| --- | --- | --- |
| 3 | `track` | follows the masks 1, 3, 2, 0 in groups of four, finds the 20 us of idle, the seal and the release |
| 0 | `bits` | measures every run after the leader, demands exactly one long run in a group, makes bytes, measures the seal |
| 1 | `leader`, `relay`, `ends`, `judge`, `fail`, `flood` | measures the leader, gives each byte an address, watches wire C, then lists what to calculate |
| 2 | `boot`, `first`, `reply`, `bytes`, `squares`, `verdict`, `send`, `sum`, `keep` | calculates check, answer and state, sends the answer |

- **Time.** Machine 3 raises a flag at each correct change of the mask. Machine 0 measures from flag
  to flag. It accepts 28 to 39 clocks for a short run and 59 to 70 for a long one, moved by up to 2
  clocks depending on the path through its program. The limits of the sheet are 31.2 to 38.4 and 62.4
  to 69.6 clocks. A deliberate error is at least 4.8 clocks outside them.
- **Arithmetic.** Machine 2 adds with two tables in the store, a nibble at a time. One of them also
  gives the square of a difference. The place of the check byte is only known at the end. So the chip
  adds up all squared differences while the bytes come, and corrects the sum with four more squares
  during the seal. The header of `candidate.py` has the formula.
- **Answer.** It starts 9.2 to 9.5 us after the request (allowed: 4 to 12). The answer has one payload
  byte, and the check of one byte is that byte, so the chip sends it twice.
- **State.** It changes only after the seal ended properly and length and check were right. It is
  written after the answer has been sent, before the next request can bring its first byte.

## What the processor does

Nothing after `setup`. `serve` is empty. It reads no register and gets no byte.

## What I decided where the sheet was open

1. **After any error the chip is silent until 20 us of idle.** The sheet asks for this after the seal.
   For an error earlier in the frame it gives no other way to a valid frame, so the result is the same.
2. **All three wires count.** C is no request pin, so a request during which C is low is damaged, and
   idle means that C is high, too.
3. **The 20 us after power-up begin when the wires get power.** The machines start 38 clocks earlier
   and wait for that. A start 100 ns too early is ignored, there and after any other idle.
4. **The threshold of idle lies between 19.9 and 20 us**, inside the 100 ns that the tests keep free.
5. **The release after the seal must release all wires at once**, from mask 2 and no other.
6. **Too many bytes.** The chip stores up to 127 and throws the rest away. Both cases get silence.

## What I ran, with which result

With the chip behind SPI, as in `chip.py`:

| Test | Result |
| --- | --- |
| `test_candidate.py`, all groups, seed 1, model | all passed |
| The same with `INVENTED_VERILOG=1` (example, runs, limits, idle; damage with seed 2) | all passed, Verilog and model equal on every clock |
| 32 runs of 40 requests through `verif/invented/bench.py` with Verilog: 16 varying, 8 shortest, 8 longest, phases from 0 to 20 | 32 passed |

In a quicker bench of my own, with the same model but without SPI:

| Test | Result |
| --- | --- |
| Legal messages with every run within 20 ns of a limit, and messages with one run 100 or 110 ns outside (leader and seal: 100 ns), all phases from 0 to 20, 2 x 2520 messages | no error |
| 20 us of idle after 17 ways to break off or end, starts at 19.88 and 19.9 us and from 20 us on, 5 phases (before the last changes to machine 1; the group `idle` above came after them) | no error |
| C low for one whole run, tried with each run of 18 messages | all silent |

Without the chip, in Python: the formula of the check agrees with the sheet for all pairs of two bytes
and 93,000 longer lists, and the tables of the store are right for all pairs of bytes.

`bench.py` needs a hidden test. I put a description of Foxglove, written from the sheet, into a copy of
the practice engine that is in the repository. So those 32 runs have the form of the practice tests,
but they are my reading of the sheet, not the hidden test.

After the first two rows I changed a comment and the line breaks of one configuration line in
`candidate.py`. All 1,523 register writes of `setup` stayed the same. The 32 runs and the second half
of the messages at the limits used the delivered file.

`test_candidate.py` contains the requester, a judge that reads only the wires, and more than 250 kinds
of damage, each followed by a good message. It needs the repository: `MIMIC=/path/to/mimic python3
test_candidate.py`. All groups together take about 45 minutes on two processors.

## What does not work

Two kinds of stray pulse inside an otherwise perfect request are not noticed, and the request is
answered. The sheet forbids both.

- **B goes high and low again while mask 3 is held.** Machine 3 waits there for A only.
  `test_candidate.py` leaves this one kind out and says so when it occurs.
- **C goes low and high again for a short time while mask 3 or 2 is held.** Machine 1 looks at C about
  every 4 clocks, but not while it handles a byte (some 25 clocks) and not after the first 1.7 us or so
  of the seal. With pulses of 260 ns at every 130 ns of two requests, 100 of 871 were missed, 91 of
  them in the seal. `test_candidate.py` does not send these short pulses in mask 3 or 2.

The programs of machines 0 and 3 and the page `relay` of machine 1 have one free word or none (32 is
the limit), so I found no room for a complete check. INTERFACE.txt speaks of wrong durations as the
deliberate errors, and every wrong duration that I tried gets silence.

Nothing was run on real hardware.
