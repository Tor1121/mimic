# Program 54, Pine Comet: report

**It works in every request run I made with the delivered program that follows the sheet or is damaged in a way the sheet
describes.** The chip needs the processor (`ALONE` is not set). The gaps I know of are listed under "What does not work".
None of them is touched by a request of the usual kinds. The hidden test itself was not available, of course.

## What the chip does

All four machines, both CRC units (as wires only) and the store are in use. Six pages of program are swapped.

| Machine | While a frame comes in | While an answer goes out |
| --- | --- | --- |
| 0 `watch` | Follows the mask on every clock with `mov pc, pins`: one program word for each mask. Shows machine 1 when a run goes from masks 1-6 to 7-14, and tells machines 2 and 3 when mask 15 or idle has come | Waits |
| 1 `runs`, `feed` | Times both runs of a record in windows of 7 clocks, and the closing mask | Sends the leader and the gap, hands over one record at a time |
| 2 `read`, `send` | Notes every change of the mask. The store turns the two masks and widths into a byte | The store turns each byte into runs and turns the masks. Sends all runs and begins the closing mask |
| 3 `pause`, `frame` | Finds 22 us of idle and the 0.8 to 12.4 us window of the receipt. Measures leader, gap and delimiters. The delimiter windows follow the measured leader, because U changes them | Ends the closing mask |

The answer uses a leader of 173 clocks, so U is 300 ns, and k*14 + 3 clocks for a run, which is legal for k = 1 to 7. The closing
mask lasts 203 or 204 clocks. The answer began 7145 to 7166 ns after the request in all runs. That is inside 1050+T to
12900+T for every T, so the chip does not need n. If the processor is slow, the answer starts
later, at the latest about 12.4 us after the request. After that the chip gives up the answer. I measured both.

## What the processor does

It sees 16-bit words from machine 3 and nothing else:

- "A leader and its gap were right": one value for a request, one for a receipt.
- For each record the whole byte (or "damaged") and a number for the delimiter: 31, 30, 29 mean k = 7, 8, 9. Anything else means wrong.
- "The frame is over": closed properly as a request, closed properly as a receipt, or not.

It then edits the list of records (k = 8 and 9), inverts bytes by `r*85` (each r covers every second bit or all of them, known from the byte before), checks
c, keeps s, and calculates y, z and the answer. For each coded byte of the answer it sends the byte and a number for the
rotation of the masks, h % 14, both written as addresses in the chip's table. The chip decides which runs that is, and when.

It uses the SPI port and the interrupt pin. It reads no register that shows pads or program counters, and never a level, a
duration or a count of clocks.

## What I decided where the sheet was open

| Question | Decision |
| --- | --- |
| Which delay for the answer? | One fixed time that is legal for every n |
| How are widths judged with a clock of 20.8 ns? | Whole clocks. All legal widths fit and everything 100 ns outside does not, checked for each k and U. W runs need no U for that. Leader and delimiter do |
| When does the state change if the receipt is bad? | The change at the end of the request stays. The change by the receipt does not happen |
| Is a receipt outside 800 to 12400 ns a receipt? | No. It is ignored, and the next request needs its idle time |
| Repairs in a receipt | Not allowed ("for request repairs below only"), so the receipt is invalid |
| k = 8 or 9 on an empty list | The request is dead, as the sheet says for a missing target. More edits do not help |
| Record without runs | Damage that cannot be edited away |
| 33 coded bytes | Counted after the edits, not before |
| Mask 5 for 4200 ns, then another mask than idle | Only a damaged run. It can be edited away |

## What I ran

`test_candidate.py` has a requester and a judge written from the sheet. They share no code with `candidate.py`. The judge sees
only the wires. Every run in this table is a run of the delivered `candidate.py`, and every one passed. "Verilog" means that the chip's
Verilog ran along and agreed with the model on every clock. "Three timings" are varying, all shortest and all longest times.

| Suite | What | Runs |
| --- | --- | --- |
| `example` | The printed trace is rebuilt bit by bit, then sent to the chip | 1, Verilog |
| `standard` | 40 mixed requests, 1 to 32 bytes, 6 repaired, 12 damaged | Seeds 41, 42 at phases 0, 7, 14, 20, three timings, Verilog. Seeds 61, 62 at phases 4, 17, three timings, model |
| `damage` | 121 kinds of damage or oddity, most followed by a good request (242 requests) | Seed 3 at phase 7 and seed 1 at phases 0, 20, three timings, Verilog. Seed 4 at phase 13, three timings, model |
| `edges` | Every k at its limits and 100 ns outside, at six leader lengths (262 requests) | Phases 0, 14, three timings, Verilog |
| `dense` | 32 bytes, 33 records of 9 U, every record sent three times | Seed 3, phases 0, 7, three timings, Verilog |
| `receipts` | 16 bad or missing receipts, each followed by a good request | Seed 3, phases 0, 7, 14, 20, three timings, Verilog |
| `releases` | A wire let go at each of 130 clocks, next request after exactly 22000 ns (260 requests) | Phase 3, three timings, Verilog |
| `fuzz` | Random changes to repaired requests. A second parser in the test says what each is worth (120 requests) | Seeds 51 to 54 and 63 to 66 at phase 5, varying, Verilog. Seed 62 at phase 11, three timings, Verilog. Seeds 61 to 63 at phase 13, three timings, model |
| `records` | A record of a good request is replaced by random runs, 300 times. None may be answered | Seed 1 at phase 5, three timings, Verilog |
| `pauses` | The pause before a request and the length of wrong records grow clock by clock (360 requests) | Seed 1 at phase 6, three timings, Verilog |

Three more checks used tools of mine that are not in the delivery:

- **Every record of one or two runs**, masks 1 to 14: singles with k = 1 to 9, all 8918 pairs with k = 1 to 7, and 2500 longer random
  records. I compared the word that the processor gets with the sheet: 11544 records, none wrong. This check reads the words, not the wires.
- **The repository's `bench.py`** with my own description of Pine Comet for its practice `link.py`: 20 runs of 40 requests with random seeds, timings
  and phases, Verilog, all passed.
- **Random noise** on the wires, from splinters of one clock to masks stuck for 60 us, often after a right leader, 360 times. The good request
  that followed at least 45 us later was answered every time.

Earlier versions failed many runs. The errors found last are worth knowing, because my standard runs had passed with all of them:

- A wrong record whose width code happened to fit an unused word of the store was taken for a good byte. `damage` found it. The check of
  every record found that the same could happen when the width code came one or two clocks late.
- A wait of machine 3 lost one clock when it was repeated just as mask 15 came. After a long wrong record a delimiter with the shortest legal
  width was then refused. `fuzz` seed 62 found it, and I wrote `pauses` for it.
- When mask 15 stayed for 30 us, machine 3 waited for much too long. The noise found it.

The Verilog was built with Verilator 5.020.

## What does not work, or only nearly

I know of these cases. None of them is in the lists of the brief, but the sheet asks for them:

1. **The leader's mask is looked at once**, 0.1 us after its fall. If it changes later without a pause between, and the length is right,
   the chip does not notice.
2. **Idle is accepted a little too early**: from about 21.7 us after a frame, and from about 20.8 us after power-up or after other traffic,
   instead of 22 us. The legal minimum is always accepted.
3. **After traffic that was no frame at all**, a request can be lost if it comes almost as soon as the sheet allows. I saw it after a lone pulse on A of
   1.2 us or less (1.4 us did no harm), and after three short pulses of which the first was on A. After the same pulses that began on B nothing
   was lost, nor when A, A and B, or all wires were stuck low for 30 us. After the lone pulse 24 us were enough. The request after the lost one
   works again.
4. **Runs shorter than about 0.2 us** can be missed, so a record with such a splinter may pass if its two widths still fit.
5. **Two limits of a delimiter** (k = 7 short, k = 9 long) can be wrong by one clock for leaders in the middle of the range. It would take a width
   within a few ns of "100 ns outside". `edges` did not hit it.
6. **On a real board** pad 4 must be low, because `mov pc, pins` reads five pads. In the tests it is.

## How to run it

    MIMIC=/path/to/mimic python3 test_candidate.py                 the example and three standard runs
    MIMIC=/path/to/mimic python3 test_candidate.py damage --mode min --phase 7
    MIMIC=/path/to/mimic INVENTED_VERILOG=1 python3 test_candidate.py standard
