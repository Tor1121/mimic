# 06 Puffin: report

**The chip answers alone** (`ALONE = True`). The processor loads it in `setup` and does nothing
afterwards. Every message I sent it, valid or damaged, was treated as the sheet says. I know of no
request the tests may send that it gets wrong.

## What the chip does

| Machine | Work |
| --- | --- |
| 0 `body` | Measures every run after the leader: pauses, k=1 and k=2 masks, the seal. Four symbols make one word for machine 1. A run outside its limits ends the message. |
| 1 `main`, `control` | Turns symbols into bytes, adds them up, counts them (2 to 33). At the seal it takes the check byte out of the sum. |
| 2 `largest` to `send`, 8 pages | Looks up whether every symbol exists, counts ones, keeps the largest byte. After the seal it compares the check, calculates the two answer bytes and their check, and sends the answer. |
| 3 `watch` | Finds 50000 ns of idle, measures the leader (only A sunk), and flags a mask that changes into another one without idle in between. |

- The lower half of the store holds one table of 256 words that compares and checks symbols, two of
  256 words for the answer's symbols and the number of ones, and one counter. The upper half holds
  ten pages of program.
- Limits lie between the last legal and the first wrong length the chip can see. For example a k=1
  run is accepted from 51 to 69 samples of 20.83 ns. Legal ones are 52 to 68, wrong ones at most 48
  or at least 72.
- An answer uses 58 clocks for k=1 (1208 ns), 113 for k=2 (2354 ns), 59 to 61 for a pause,
  482 for the leader (10042 ns) and 642 for the seal (13375 ns).
- Answers started 16.5 to 27.9 us after the request (allowed: 12 to 30 us). The time depends on the
  bytes, because sums are made by counting. The slowest is 32 bytes of FF. From the lengths of the
  loops I expect no other request to need more than about 28.1 us.

## What the processor does

Nothing after `setup`. `serve` returns at once.

## What I decided where the sheet was open

1. **The answer's check** uses the largest byte of the answer, `max([sum % 256, max(x)])`, not the
   largest byte of the request. The sheet says "for either direction x is its list of n payload bytes".
   The printed example (FF CA, check 0B) agrees.
2. **After any mistake** the chip ignores the wires until 50000 ns of idle, whether or not a seal
   follows. Without a seal the sheet has the unfinished frame go on until that timeout, and it can no
   longer become valid, so both readings give the same silence.
3. **A seal is recognised only as C alone for k=12, then idle.** If C is let go while another wire
   falls, that is no closure and the message is damaged.
4. **Activity after a valid closure** and before the answer is ignored, as "ignore further input" says.
   I did not test this: the requester is not allowed to do it.
5. **An idle time between 49900 and 50000 ns** may count as either. The chip changes its mind near
   49950 ns, also after power-up.
6. **Wires that move at slightly different times.** "Apply each mask at once" means that a mask of
   100 ns or more is a run of its own, so the message is damaged. A mask that stands for less than
   about 60 ns can go unseen, because the chip looks at the wires every 20.83 ns.

## What I ran

The Verilog and the model agreed on every clock of every run in the first two rows.

| What | Result |
| --- | --- |
| `test_candidate.py` with `INVENTED_VERILOG=1`: `vary1`, `vary2`, `vary3`, `min`, `max`, `limits1`, `broken`, `hardest`, each at phases 0, 7, 14, 20; `limits2` and `bytes0` to `bytes3` at phase 11 | 37 trials, all pass |
| The repository's `bench.py` with `INVENTED_VERILOG=1` and a Puffin engine I wrote in the form of the practice engine, 40 requests a run: vary (3 seeds), min, max, at phases 0, 3, 7, 14, 20 | 5 runs, all PASS |
| A faster bench of my own around the same Verilog. Random messages, just over half of them changed in one of 17 ways (durations, masks, checks, missing, doubled and split runs, glitches, broken off, wrong number of bytes), random speeds, pauses and phases | 14400 messages, none wrong |
| The same bench, aimed: 32 equal bytes for all 256 values, all single bytes, every kind of run at both limits and 100 ns outside, broken off after every run, 49900 ns of idle, 33 to 1030 bytes, wires held low up to 3 ms, wires that move 100 to 249 ns apart, pauses up to 350 us | 7124 messages, none wrong |

The faster bench is not in the delivery. Its judge is the one in `test_candidate.py`.

`test_candidate.py` holds the requester, a judge that sees only the wires, and the sheet's worked
exchange as a check of my own reading. Run it with

    INVENTED_VERILOG=1 python3 test_candidate.py --repo PATH_TO_MIMIC --phase 0 7 14 20

or with pytest and `MIMIC` set to the repository. One trial takes one to four minutes.

## What does not work, or was not tried

- See 6 above for masks shorter than about 60 ns.
- The number of bytes is counted in 16 bits. A single message of more than about 65000 bytes was not
  tried and could be taken for a short one if its check also happened to fit.
- Nothing ran on real hardware. Everything here is the model and the Verilog.
