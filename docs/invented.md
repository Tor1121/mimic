# Forty invented protocols

**All 40 work. One chip, final before the first program was written, speaks 40 protocols that
were invented to test it:** 200 of 200 runs, 8,000 requests, every answer right, on the chip's model and its
Verilog. In 11 of them the chip did everything alone.

In the other 29 a small processor beside the chip calculates.
[Our rules](#what-the-chip-does-and-what-a-processor-may-do) also say what that processor may
not do, and that a program which breaks this fails even with right answers. A fresh AI session
judged all 40. **By that strict rule 26 programs count, 10 do not, and 4 can be read either way.**

| Level | Right answers | Also keep the strict rule | Can be read either way | The chip alone |
| --- | --- | --- | --- | --- |
| Easy | 10 of 10 | 10 | 0 | 9 |
| Medium | 16 of 16 | 14 | 1 | 2 |
| Hard | 14 of 14 | 2 | 3 | 0 |
| **All** | **40 of 40** | **26** | **4** | **11** |

[results.tsv](../verif/invented/results.tsv) has all runs, [programs](../verif/invented/programs) the programs, and [delivered](../verif/invented/delivered) the original zips.

The packages were handed out on December 29. The writers are 40 fresh sessions
of Claude Opus 5.6 at its high setting. All of them hold the chip as it was at commit
[`f4e61ed`](https://github.com/Tor1121/mimic/tree/f4e61edb44ec9807b6034c5ddb88caeef49ee88e),
and [packages.sha256](../verif/invented/packages.sha256) lists their hashes. Sessions that the
account's limit on running sessions had stopped were told only to continue. This
page fixes the rules first, so that the result can be checked against them.

Our earlier blind rounds used protocols that exist. An AI writer may have seen
those before. So for this round another AI tool **invented 40 new protocols**. Each has its own way to show a bit and its own check. The
chip has to be the device: it receives a request, recognises a damaged one,
and answers in time.

40 fresh AI sessions each get one description and the frozen chip. The
requests that test their programs stay sealed until all programs are in, and a
public random number then chooses them.

## The forty

| Level, named by the inventor | Sheets | Names |
| --- | --- | --- |
| Easy, 10 | 01 to 10 | Copperleaf, Sandglass, Lime Kite, Dewpath, Kestrel, Puffin, Starling, Ochre Bell, Mosslight, Driftwood |
| Medium, 16 | 11 to 26 | Harbor Mint, Foxglove, Snowcap, Brass Orchard, Amber Stair, Nighthawk, Wicker, Brookstone, Quince, Rain Barrel, Silver Loom, Painted Fin, Chalk Garden, Rust Finch, Porcelain, Juniper |
| Hard, 14 | 41 to 54 | Willow Fen, Saffron Gull, Marble Estuary, Dusky Aster, Elm Lantern, Bramble Ferry, Osprey, Hazel Spire, Birch Delta, Orchid Sound, Slate Minnow, Clover Bay, Tawny Owl, Pine Comet |

All 40 are run and all 40 results are published. The three levels get a score
each, next to the total.

## The independent review

The judge was a fresh session of the AI tool that had invented the protocols. The session itself had not
taken part. It wrote down how it would judge before it opened a program, and it read all 40.
[Its report](../verif/invented/review/REVIEW.md) has the reason for each. It also ran 12 programs again, chosen by
a rule fixed in advance: **all 60 runs gave our results.**

**Where the ten break the rule.** Most hard sheets hide a byte in a pattern of several wires and
times. In 42, 43, 45, 46, 50 and 51 the chip measures and names the parts, and the processor
puts the byte together or recognises the end of a message. In 48 and 54 it also judges a length. In 21 and 49 the
chip sends it something about a level or a time that it does not need.

**The four in between** are 19, 41, 47 and 52. The chip makes a whole byte, and the
processor then changes it in a way that depends on the byte before. The rule allows a "fixed"
change. If forced to decide, the reviewer would count all four as breaking it.

**What this says about the chip:** it handles all the wires and times of a hard protocol, but
its machines have too little room to also put complicated bytes together.

**What the review found in our test.** We then [checked both points](../verif/invented/extra.py)
with the first scored run of every program, on the model ([results](../verif/invented/extra.tsv)).

- **The interrupt pin.** Programs 16 and 49 wait for the chip's interrupt but never switch its
  pin on. Our test read the signal inside the chip and did not notice. With the
  real pin 38 of the 40 pass as delivered, and these two fail. Each needs one more bit in its setup. With that bit
  both pass all 5 runs. We leave their score as it is, because the test we gave the writers showed no fault.
- **Both ends at once.** If a program pulls a wire low while the other end does too, our test sees
  nothing. It does not happen in any of the 40 runs.

## What the chip does and what a processor may do

Mimic is made for wires, and it has almost no arithmetic. Nearly every sheet
has its own checksum, and most are not CRCs. So a small processor beside the
chip may calculate, as it would next to a Pico's PIO:

- **The chip deals with the wires.** It finds messages, turns signals into
  bytes, measures every duration, rejects illegal ones and makes every change
  of the answer at the right time.
- **The processor deals with bytes.** It gets decoded bytes and signs the chip
  has decided on, calculates, and gives bytes back. It never sees a level or a
  time. Each of its accesses over SPI costs the real number of clocks and
  another 24 for thinking.

A program in which the chip needs no help at all after loading also counts in
a second score. The complete rules are in the
[instructions every writer gets](../verif/invented/BRIEF.md).

**We chose this split after two practice protocols and before anyone here had
seen one of the forty.** Without it most of the round would have tested
arithmetic, which we already know the chip does not have.

## When a program passes

It passes if every answer in **five runs of 40 requests** is right, to the
nanosecond limits of its sheet: three runs with varying times, one with all
times at their shortest and one at their longest. Damaged requests must get
silence. The chip's model and its Verilog run side by side and must agree on
every clock. One wrong or late answer in 200 requests is a fail.

Every writer delivers once. We published [the hashes of all 40 deliveries](../verif/invented/deliveries.tsv)
on December 30, 2026 at 13:46 UTC, together with the number of a future round of the
public random source [drand](https://drand.love/): 35279212. It was drawn at 14:30 UTC, and
[its number](../verif/invented/drand.json) gave the requests. We checked its signature, and so did the reviewer.
[invented.py](../verif/invented/invented.py) does the other steps, and
[its test](../verif/invented/test_invented.py) rehearses them.

**One thing did not go as planned.** A time limit of our own workspace stopped number
54 before it had a result. We ran it again from the start with the same requests.

**Does the test catch a wrong program?** We gave it five: one with a single wrong bit in the
check, one that also answers damaged requests, one that forgets the receipt, a program for another
sheet, and the right one. The four wrong ones failed, and the right one passed.

## The sealed files

| File | SHA-256 |
| --- | --- |
| sheets-v3.zip, sheets 01 to 40 | `f9bd41f958ef6aa888d392500daf1c9900fc98fb1771ee65bbf7b48b06e967b7` |
| hidden-v3.zip, their tests | `76b68bf8ceb5eefd36c85973b958d640bde5475fe91f246d9b693fed9ffa4d87` |
| sheets-hard2.zip, sheets 41 to 54 | `9849c1cb0b6c8da90214828dcf17e88ace0e9b2d7ce0c3bbe459b3adfcd9798c` |
| hidden-hard2.zip, their tests | `e5504fd64ef26b768e88edd95cbc95bc47c658f6eabc2c0f52d8e4bf74cbcedd` |

All four are [in the repository](../verif/invented/sealed) now.

## What we changed before the start

**The sheets were corrected twice.** A second AI chat built all 40 from the
first sheets alone and marked every one as unclear, for two questions that
came back in each. Version 2 answers them. Then a practice protocol showed a
fault in the tests: they damaged a pulse by one nanosecond, and a 48 MHz chip
looks at a wire only every 21. By the inventor's count a perfect 48 MHz device
would have passed 1 of the 40. In version 3 every damage is at least 100 ns
outside the limit, and such a device passes all 40.

| Older version | SHA-256 |
| --- | --- |
| sheets.zip | `9edd67a0843346d4fd02c0647d4b2915229904637d48e23360e74c2627b63d16` |
| hidden.zip | `24415dce1fa094a74b9bc3da9f35be58b46fb400aa017f50e1a62b65dfcdd403` |
| sheets-v2.zip | `fd87117be9911f06f84dcd2db7efb268aa5bfc2339c3ea7f926b9de9463306f2` |
| hidden-v2.zip | `28b6cf8e188e86c0268e957552887d2b9eddcfa48c4dc7f7b165a096b80dec4b` |

**The 14 hard sheets were replaced.** The first ones, 27 to 40, wanted an
answer to begin at most 2.0 to 2.6 µs after the request. Reading one byte over
our SPI port takes 2.5 µs, so the processor can hardly help in that time, and we
expect the chip to fail nearly all of them. **That is a limit of the
chip, and it is not part of the score.** We asked for 14 new hard sheets
with more time: the answer may begin 12 µs or later after the
request. The inventor was told to make nothing else easier. Whether they are as
hard as the first 14, nobody has measured.

## What practice showed

Both practice protocols are [in the repository](../verif/invented/practice/FORMAT.md)
with their sheets, tests and [our programs](../verif/invented/rehearsal/lane.py).
They were not blind: we had read the tests.

- **Practice Lane**, easy: 5 of 5 runs passed.
- **Practice Ridge**, hard, with an answer due after 2.1 to 2.4 µs: 1 of 5
  runs passed, the one with the slowest times. In the others the processor
  fell behind on long messages.

**Then we rehearsed the instructions.** One fresh AI session got the package of
a writer, for Practice Lane, without our program and without the hidden tests.
Its [program](../verif/invented/rehearsal/lane_alone.py) passed 5 of 5 runs, and
**the chip did everything alone**, the checksum and the calculated answer
included. It is not part of the score. The 40 writers get this program as a
third example.

## What this round cannot show

- The wires are simulated. No real device speaks these protocols. A [test on the
  FPGA board](../verif/invented/board/README.md) is prepared for the 11 programs that need no processor.
- An AI invented them, so they show what an AI finds difficult.
- The numbers from the inventor's side, such as 1 of 40, are its own report. We
  repeated its checks only on the practice pair.
- The writers know the chip only from this repository, but they are given
  three worked examples. Earlier rounds had other help. The scores do not compare.
