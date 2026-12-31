# Program 51, Slate Minnow

**It works.** Every run on the final file passed, with the chip's model and with its Verilog. The processor
helps, so `ALONE = False`. Damage that is only just 100 ns outside a limit is sometimes accepted, as listed
under "What does not work".

## What the chip does

The four wires are inverted at the input, so the machines see the masks of the sheet.

| Machine | Work |
| --- | --- |
| 0 `groups` | Finds every change inside a record. For each run it decides: height 1, 2, 3, 4 or 6, or damaged. Packs one record into one word. |
| 1 `marks` | Measures the delimiters: 7, 8, 9 or none of them. Puts that sign on the record and hands it to the processor. Also says "a frame begins". |
| 2 `close` / `send` | Checks that the gap after the leader is not too short or too long, finds idle inside a frame, measures the closing mask, says "ended properly". Its second page, loaded from the store, sends the answer with all its times. |
| 3 `front` | Measures 22000 ns of idle and the leader of a request, or the leader of a receipt after a shorter idle. Starts the other three. |

A run has one fixed window per height, wide enough for every U from 300 to 309 ns. The answer uses a leader
of 3625 ns, so its U is 302 ns.

## What the processor does

It gets one word per record from the queue of machine 1: up to four symbols of seven bits, the mask and a
3-bit code for the height, plus the sign of the delimiter and a bit for "more than four runs". Code 0 means
that the chip found the run damaged. From the queue of machine 2 it gets "ended properly" with the
closing mask, 5 or 9.

It then

- does the repairs (append, replace the last, replace the one before),
- finds the byte of each record by the unique match of the sheet, checks length and check byte,
- calculates the answer and keeps `s`,
- writes one word per record of the answer, the masks and heights of its runs, or a zero for silence,
- compares the receipt and only then changes `s` again.

It gets no level, no time and no count, and it reads no register that shows pads or program counters. A height
is a symbol of the sheet's code: the chip has measured it and decided on it. In the other direction, the chip
turns a height into a time.

## What I decided where the sheet was open

- **Repairs before the check of a record.** A damaged run, a wrong mask, or a record with too many runs only
  matters if that record is still there at the close. An empty record, a delimiter that is not 7, 8 or 9 and
  idle in the body can never be repaired.
- **Repair with 9** needs two records, with 8 one record. Otherwise the request is invalid.
- **Records replaced by a damaged one** become damaged. A later repair can still help.
- **Repairs in a receipt** make it invalid: the sheet gives them only to requests.
- **Start of the answer:** the sheet allows 1050+T to 12300+T ns. The answer starts as soon as the first words
  are there. In my own test it was 7755 to 10801 ns after the request, with T already taken off.
- **A bad or missing receipt** changes nothing. The next request is a new one.
- **A receipt has to start early enough** by a time limit of the chip, about 300 ns more generous than the
  12400 ns of the sheet.

## What I ran

All with `candidate.py` as delivered.

| Test | Result |
| --- | --- |
| The printed exchange of the sheet, against my own encoder, decoder and operation | right |
| `test_candidate.py`, seed 0, all five sets, varied, shortest and longest times, phases 0, 7, 14, 20 | 60 of 60 runs pass |
| `test_candidate.py` with `INVENTED_VERILOG=1`, seed 3, all five sets, varied, shortest and longest times, phase 7 | 15 of 15 runs pass, every clock identical |
| The generator and judge of the practice kit (`practice/hidden/link.py`), to which I gave this protocol, 40 requests a run, random seeds and phases 0 to 20, in the ratio of the real score (3 varied, 1 shortest, 1 longest) | 120 of 120 runs pass |
| The same with `INVENTED_VERILOG=1` | 15 of 15 runs pass, every clock identical |
| Every limit exactly on the legal side: leader, gap, heights 1, 2, 3, 4, 6, delimiters 7, 8, 9, close, each from below and above | 1320 of 1320 requests answered |
| The next good request after exactly 22000 ns, after seven kinds of broken traffic | 280 of 280 answered |

`test_candidate.py` has five sets: `mix` (valid, repaired and 17 kinds of damage), `edge` (one duration that is
illegal for every U, often by just 100 ns), `long` (33 records with the shortest codes at full speed, in both
directions), `every` (all byte values) and `receipt` (right, missing, wrong, damaged and late ones). Its
requester judges every answer to the nanosecond and sends the receipts. Run it with

    MIMIC=/path/to/mimic python3 test_candidate.py --seeds 0 --phases 0,7,14,20

The practice judge and the two limit tests were tools of mine and are not in the zip.

An earlier version failed 1 of 15 runs with the practice judge: a request that was cut off while all four wires
were low, followed by the next one after exactly 22000 ns. That is fixed, and the runs above came after it.

## What does not work

**Damage at exactly 100 ns.** The windows do not follow the U of the single frame. A duration that is illegal
for every U from 300 to 309 ns was always refused in the tests, but for the gap (next table). One that is
illegal only for the U of its own frame can be accepted. Of 60 requests each, with one duration exactly 100 ns
outside the limit of its frame, so many were wrongly answered:

| Duration | too short | too long |
| --- | ---: | ---: |
| leader, close, heights 1 and 2 | 0 | 0 |
| height 3 | 2 | 1 |
| height 4 | 3 | 0 |
| height 6 | 3 | 8 |
| gap after the leader | 15 | 2 |
| delimiter 7 | 30 | 0 |
| delimiter 8 | 31 | 7 |
| delimiter 9 | 29 | 27 |

**The gap after the leader** can pass from about 480 ns on. The legal shortest is 600 ns.

**Idle of 21900 ns** was refused in every case after an ordinary cut or badly closed request. It was accepted
in 25 of 120 tries when the traffic before was a lone short pulse or stray run on the wires.

**A receipt that starts less than 800 ns after the answer** is not refused, and one between 12400 and about
12700 ns is accepted too.
