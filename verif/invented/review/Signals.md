# Processor boundary, program by program

Each numbered section cites lines of `../programs/NN/candidate.py`. Rule numbers refer to [BRIEF.md](../BRIEF.md#the-rule-for-the-processor). Read the assembly, generated code and tables, shift directions, thresholds, links, IRQ masks and Python together. Values below describe the encoding on intended traffic and the error paths in the implementation. A sign records what the chip decided. It does not certify the decision for all possible malformed inputs.

## Shared notation and transport

* RXm is the processor reading machine m's FIFO. TXm is the reverse. Pn is output pad n. I=RXm means the interrupt is a nonempty notification, I=TXm means space. No additional processor interrupt or pad inputs unless listed. Internal IRQ flags, links, store accesses and watchdogs stay on chip unless explicitly exported. Setup loads instructions, tables, configuration and constants before power. The lists below cover traffic after setup.
* SPI status S (also returned on reads) bits m and 4+m for m=0…3 mean RXm nonempty and TXm not full. Poll uses only the stated bits. Blocking puts read FSTAT (bits m,8+m,16+m,24+m = RX full, RX empty, TX full, TX empty, remaining bits reserved) for 16+m. Level reads get FLEVEL, bits 8m+3:8m TX occupancy and 8m+7:8m+4 RX occupancy. These are queue conditions, with no individual wire meaning. See sw/mimic/spi.py:90–137, host.py:580–598 and docs/registers.md:55–66. Simulation steps while waiting advance the chip. I checked for host decisions based on their count.
* Bit 0 is least significant. For 10–26 the heading gives wire order from mask bit 0 up, request → answer. Within a field the low bit is the low bit of the indicated number unless reversed. ~ complements within that width. Leading zero extension and transmit fill have no wire meaning. k denotes the sheet's run class and a mask denotes sunk wires in **sheet order** unless specified. v denotes a group in transmission order. B is a coded byte including any packing, whitening or check. x and y are unpacked request and answer. Each sheet's GROUP CODE and PACKING AND CHECK define the mapping. A time or mask in the explanation of B describes its origin, not an additional input.
* For 01–09, 11 and 12 the declaration and last two lines are cited in the summary. In all eleven the entire post-setup function is `pass`. No import, callback, thread or setup side effect runs a processor task later. The loop at chip.py:143–144 advances the simulator itself. Even intermediate measurements such as the runs in 04 and leader flags in 11 go only to chip machines. No received or transmitted host words after setup.

## 10 · KEEPS · AB → BA

* 90–128,164–175,233–248. S3 selects RX3 zero, a fall after idle, clearing the buffer. S2 selects RX2. Bit 8 marks data, 7:0 = B, four high-first pairs with high bit from B versus A exit, low bit from B versus A entry around the overlap. Zero means damage. At seal the marker is 1 shifted by twice the unfinished group count with any such pairs below it. Only 1 is whole. Other nonzero short words reject as a unit. No unfinished data is assembled. The first byte is the check.
* 130–162,211–252. Checks size and weighted sum, combines mirrored bytes and index, sends TX2 zero or group count then four pair-reversed bytes per little-endian word, check first, padded through the next word (blocking puts). The chip determines closure and clocks the lanes. Lines 54–67 allow using this end sign and computing a reply.

## 13 · KEEPS · ABC → ABC

* 66–108,150–185,275–297,305–329. I=RX1. In each high-first nibble, bits 3:2 = entry mask minus one, bits 1:0 = 3 minus the all-low run's extra units, so swap pairs and invert the latter to recover v. High byte zero. FFFF/FFFE report termination with whole/unfinished byte respectively (X is the half selector). P12 independently qualifies a legal seal and preceding runs. Host collects after closure and acts once on both conditions.
* 189–225,301–345. Checks count and leading check, XORs through the three-byte state. TX2 zero or payload length then check and y nibble-swapped, four per little-endian word, blocking for overflow. Chip times the groups. Lines 61–67 allow both signs, fixed conversion and state.

## 14 · KEEPS · AB → BA

* 56–107,195–209,213–226. I=RX1. FFFF starts/reset. 7:0 = ~B, MSB first, from the exit mask checked against the preceding lane and short/change or long/same overlap. At a partial seal, shifting in seven bits of Y (expected mask 1 or 2) can also flush a fragment above them. Python treats any high byte as reset, otherwise buffers the low byte inverted. Such a flush clears ISR and suppresses the success IRQ at 94–95. P12 is the separate qualified completion signal after the short-run veto.
* 108–135,169–181,223–226. Reverse payload, verify trailing check, count by high bit in two state bytes. TX2 zero or 1 then four big-endian bytes (last input, counters in reverse order, check). No host completion of partial bits or measurement. Lines 55,61–65.

## 15 · KEEPS · A → B

* 67–101,201–245,261–275,279–312. I=RX1. 0 starts/reset, 1 ends cleanly, bit 8 marks a byte. Bits 7:6,5:4,3:2,1:0 are inverted pairs from first low and high of each nibble, low nibble first (k−1 for each before inversion). Chip checks third run and gap. Host reverses pair order, inverts and splits even/odd payload around the check.
* 103–140,162–171,285–324. Check and six-item recent list, TX2 nothing or 7:0 coded reply byte with bit 8 more, S6 for room. Chip waits for turn and generates the redundant run. Lines 57,61–67.

## 16 · KEEPS · ABCD → DCBA

* 75–165,297–299,313–329. I=RX2. Bits 7:0 = ~B, four high-first pairs 3−v from the complementary masks' unique lane, gap consistency checked on chip. FF above first, zero above subsequent bytes. 0300 means good end. At 156–159 a partial byte can also flush as retained pairs shifted left six OR 3 (ones above for first). It cannot cause a normal end there. Host resets on high byte, inverts data, never reconstructs a fragment.
* 169–207,259–271,329–340. Checks trailing sum and popcounts, computes differences and smoothed state. TX2 zero or FFFF then ~B in 15:8 and more at 7, S6 for room. Lines 61–67,71–73. Uses the provided desk interrupt. The physical pin routing issue in REVIEW.md is separate.

## 17 · KEEPS · AB → AC

* 63–121,270–287,319–333. I=RX1. FFFF starts, 00FF ends well. Otherwise 15:8 = ~B, 7:0 zero. Pairs low first. The chip steps its previous pair around the four values for each extra unit between A and B and checks echo parity. No host differential decoding.
* 123–161,292–343. Invert, reverse payload, verify trailing check, XOR indexed state. TX2 0 or 1 then inverted nibbles low first with bit 4 more. S6 gates refill. Chip makes differential spacing. Lines 55,61–67.

## 18 · KEEPS · ABC → BCA

* 30–72,122–140,196–215,223–235. I=RX1. Chip removes three lane bits per symbol internally. Bit 8 marks data, 7:0 = ~B from the rotating single-wire interval (one unit gives 1, two give 0), LSB first. 6 reports seal (the low tag bit is removed before the host transfer), 0 damage. Either closes buffer.
* 142–178,219–240. Invert and verify leading check, track extremes. TX2 zero or 1 and four little-endian bytes, check then two extrema and adjusted range. Chip controls rotating lanes. Lines 55,61–67.

## 19 · UNCLEAR, forced BREAKS · A → A

* 63–106,240–258,278–290. I=RX1. 0 resets, 1 ends well. Bit 8 tags four high-first pairs in 7:0. Each is low-run k−1, i.e. v XOR the **previous recovered coded byte's** bottom pair (zero initially). Line 287 XORs that pair replicated four times. The same input word can therefore stand for four different B values in the same position.
* 108–138,262–307. Check middle byte, track equal-byte streak and XOR it into payload. TX2 FF for silence or coded length minus one then reapply the pair mask. FLEVEL TX2 for space. Chip chooses runs.
* For keeping (61–65), the wire alphabet is fully classified and grouped. A single fixed XOR recurrence on bytes needs neither clocks nor gaps. Against (55,63), the sheet puts this operation in GROUP CODE. Which bits to invert depends on actual prior data. I take “in a fixed way” to require a predetermined inversion for each position. This differs from an index-only mask. No claim that the host measured time.

## 20 · KEEPS · ABC → CBA

* 69–149,255–273,292–305. I=RX2. 00FF resets, FFFF reports good end. Otherwise 15:8 = ~B with zero below. For each low-first nibble the chip combines first lane + three times second lane + nine for a long tail. The processor just inverts.
* 151–220,278–319. Unweave even/check/odd, check, update and rotate five counters. TX3 zero or FF. Store at 512 receives coded bytes with bit 8 on last, then pointer reset. Chip table chooses lanes and gaps. Lines 55,61–67.

## 21 · BREAKS · AB → BA

* 76–116,120–142,290–309,317–345,362–367. I=RX1. FFFF starts. For each high-first nibble first run gives l=v%4, second gives l XOR h and the on-chip constant recovers h. 9:8=l, 7:6=h, 4:3 and 2:1 likewise for second nibble. 5 and 0 copy B directly (normally high in the third run, line 103), skipped by byte(). P13 rising reports seal with whole bytes, P14 vetoes overlong activity. Neither pulse width is used.
* 148–225,323–361. Check middle byte, swap indexed state. TX3 bits 15:11 = 3 times x[0]%4 for sheet T, 10:4 = group count minus one. TX2 coded bytes with bit 15 last, S6 for space. Chip computes runs and waits out delay.
* **Lines 69–70** prohibit receipt. The test for A alone at 110–112 precedes the independent pin sample. Release B at 34000 ns, assert A at 34300, then leave B released or sink it at 34342. This respects the 250 ns minimum per pin. In [the probe](probes.txt) the actual read at 363 changes from 032B to 032A hex, with identical byte data. B at that point has no data meaning. Treating it as constant padding misses a real level, even though byte() ignores it and the input is damaged.

## 22 · KEEPS · ABC → ACB

* 47–118,164–188,203–216,220–244. I=RX2, 7:0 four high-first pairs, within each the first mask's B selection is v bit 0 and second's is v bit 1, hence swap neighbors. P13:P12 = 0 idle/error, 1 collecting (clear on transition), 2 valid closure (process), 3 unused. Table handles redundant gap.
* 120–153,225–257. Check leading byte, shift three-byte state for median. TX3 zero or 1 and swapped check then swapped y. S7 for space. Chip produces the gap from the pair. Lines 55,61–67.

## 23 · KEEPS · A → A

* 64–104,144–163,230–249,256–282. I=RX1. Low byte 1 starts, 11 ends with verified seal, 0 carries B in 15:8. Each low-first pair comes from k−1 of first low and high, chip checks complements. P12 toggles on a low longer than data. Host saves its phase at START, uses a change to speculate on closure. It neither measures the interval nor commits on that sign.
* 106–142,166–170,202–217,271–292. Reverse payload, check tail, calculate running sum/carry. TX2 delay 0 or 84 ticks by length parity, then each pair in bits 3g+2:3g+1 with zero at 3g, low pair first, then 1 to close. FLEVEL TX2 for room. No queued data means silence. Only END commits. Next START discards stale work by reading TX2's shift configuration and toggling/restoring join (host.py:387–393, no wire information). This is SM2_SHIFTCTRL with bits 31:30 = 01 for joined TX, 29:25 = 12 for pull threshold, 24:20 = 0 for push threshold 32, 19:18 = 11 for right shifts and all other bits zero. Chip independently gates answer. Lines 54,61–67.

## 24 · KEEPS · ABCD → BCDA

* 23–140,352–372,401–415. I=RX1, 7:0 B. Each low-first nibble has index of sole sunk line in 1:0 and sole released line in 3:2. Chip checks the intervening all-low length. P13:P12 = 00 collecting/rearm, 01 damaged/discard, 11 ended well/process once (10 would also read as good).
* 173–215,376–426. Unweave even/check/odd, verify, conditionally replace indexed state then XOR. TX2 zero or 1 and coded bytes. FLEVEL TX2 for room. Chip computes the equality-dependent dwell. Lines 55,61–67.

## 25 · KEEPS · AB → CB

* 22–88,161–202,213–227,258–271. I=RX1. FFFF starts, else 15:8 = ~B, 7:0 zero, pairs low first from 4−k of single-lane cut. P12 gates acceptance once. Chip checks previous parity lane and current parity gap.
* 90–127,231–282. Invert, verify middle check, run stack operation. TX2 zero or bit 0 go and 7:1 extra delay selector (3 if last high bit, otherwise 0), then packed bytes. S6 for room. Chip times delay and all runs. Lines 61–67.

## 26 · KEEPS · AB → BA

* 65–100,266–282,287–325. I=RX1. 0 starts, 3 ends properly (marker plus B seal), bit 8 marks data. High nibble first. Each nibble's bit 3 selects first lane (v0), bits 2:1 are 4−k (~v3:2), bit 0 selects second lane (v1). Fixed map only. Chip checks complementary widths.
* 102–159,291–334. Verify leading check, saturate indexed sums, XOR then halve state. TX2 zero or group count minus one then coded bytes permuted as above with uninverted high pair. S6 for room. Lines 55,61–67.

## Hard sheets

All use 1/2/4/8 for A/B/C/D. Each retained record W represents a coded byte. d=0 request, 1 answer, 2 receipt. j is final byte index, p the previous coded byte or zero. See each sheet's REQUEST RECOVERY, BYTE TO RUNS and OPERATION. Delimiter codes below name chip decisions, with k identifying their sheet meanings. List edits on already decoded records are bookkeeping. Joining unresolved symbols or deciding which run patterns are valid bytes is decoding. In each section “commit receipt” means compare with expected z, rotate state by z modulo its size and XOR its first byte with z, unless specified. Silence includes no reply to receipts.

## 41 · UNCLEAR, forced BREAKS

* 113–146,220–221,278–312,335–371,395–410,516–545. I=RX3, P12 qualified close (drain once). 0 abort, FFFFFFFE failed entry/receipt, FFFFFFFC no answer started. Otherwise bits 2:0 = 110 append (7), 100 replace last (8), 000 replace penultimate (9), other invalid. Bit 3 damage, 5:4 = 10 when fifth run matches, 01 or 11 on mismatch for normal lookup (shift by one less, data then unusable). Only 5:3=100 supplies 13:6, the byte rank of the five widths on 3,12,5,10,6. Invalid entries become replaceable holes. Only append on receipt.
* 468–507,519–566. Host edits, XORs rank with 71×((p+j+d)%4) mod 256, unweaves check, updates indexed state or commits receipt. TX2 expected-mask scripts (close 9 then 5, otherwise 5, fixed 3C5A6F0 below), forced pull for unused script, page-load decode on failed start. Answer selects lead page and writes store at 380 hex, each 15:10 hop-table index and 9:0 split-table address, ending zero, resets pointer. Chip schedules and expands.
* For keeping (61–65), a complete rank byte and control signs suffice and XOR is fixed arithmetic over them. Against (55,63), the required inversion pattern for a given index varies with p. Same ruling as 19. No duration arithmetic by host.

## 42 · BREAKS

* 160–193,232–340,425–490,599–632. I=RX3. Zero begins, FFFFFFFF no receipt. Bits 2:0 = 2/1/0 drop zero/one/two then append (k=7/8/9), 3 bad, 4 bad end, 5 end. Above that one eight-bit field per triple (leading zero then seven-bit number), newest at 10:3, preceding at 18:11, ones fill unused high bits. Checks this fill for number of fields. Codes 1–120 rank an ordered triple of masks from 3,5,6,9,10,12 with local width checks, 0 invalid, 125/126 close 5/9. Invalid halves can be dropped. Receipt forbids drops.
* 500–520,619–645. Python expands both triples, rejects shared masks, ranks the remaining permutation and subtracts 97×((p XOR j XOR d)&3) to obtain B, then reverses payload, verifies leading check, updates list or commits receipt. **Line 55** reserves formation of bytes to the chip. These are two alphabet indices, not an octet plus signs. Even the cross-half code validity is decided in Python.
* 195–230,523–535,647–657. TX0 command 30, words with first/second lookup addresses in 9:0/19:10, shifted mask row in 24:20, final closing row with bit 31, restore STEP bit 15. Switch INTE to I=TX0 for refill then back. No host edge timing.

## 43 · BREAKS

* 156–252,351–368,450–480. I=RX3. Reads up to three (discard empty trailing zeros). Low 11 control, 7/19 start request/receipt, FFFFFFFF dead, 15555557/3FFFFFFF hex close 5/9 (14 repeated pairs then 11). Others low 10 append, 01 replace, 00 extend. Above, two bits per unit, earliest most significant, 01 mask 5 zero, 10 mask 10 one, 11 mask 9 continuation. Damage fills with ones ending 10 before subsequent shifts. Empty or overwide pieces rejected or marked bad. Only append for receipt.
* 377–413,429–486. Python measures piece size in pairs, compares adjoining runs, joins pieces, matches expanded run code to BYTE then unmasks by XOR with 85×((j+2d+p//16)%4). **Line 55** fails at 388–395 and 408–411. The host forms the byte from variable pieces. It then verifies trailing check and updates history or commits receipt.
* 255–308,416–426,481–491. TX3 zero or leader 2 and one word per reply byte (3:0 one mask, 7:4 zero mask, 23:8 pairs earliest low, 27:24 final close 10 else zero, 31:28 reversed continuation mask). S7 for space. Chip times output.

## 44 · KEEPS

* 32–106,249–303,323–349,403–446. I=IRQ0 OR IRQ1 rising strobes P15:12. Values 8 dead, 9 close 9, 10 close 5, 11 frame, 12 replace (9), 13 insert before last (8), 14 append (7), 15 invalid. Only append on receipt. Values 0–7 carry successive low-first triples from one chip register. Its bits 1:0,3:2,5:4,7:6 are B pairs 3,2,1,0 from the four ring steps, 9:8 start index r, 11:10 unused older shift residue. Missing four transfers marks a bad record.
* 353–373,415–446. Crucial distinction under 55,61–65 is that the table emits sig only after step four, with the byte already in X (46–62,298–302). Serializing it across pads changes transport width. Python undoes fixed pair order and checks a separate start index against p,d,j. B itself needs no prior data. Middle check, indexed state or receipt commit.
* 173–242,376–400,447–455. TX2 nothing or one word per byte. Bits 2:0 initial timing state, 6:3 shifted initial mask, then four low-first six-bit fields (pair below shifted mask), final 10<<3. S6 for space. Chip branches on digits to time the masks, lines 57,66–71.

## 45 · BREAKS

* 33–68,188–229,267–305,358–380,450–494. I=RX3, one read then optionally two more, empty zero ignored. Bits 0 idle armed, 1 receipt in window, 2 live gap/delimiter train, 3 close/turn, 4 record good, 5 and 6 crossed delimiter thresholds (sum plus 7 selects append, replace, or [P,Q]→[W,P]), 7 internal answer close ignored, 8 pause versus record. For a pause 12:9 carries complemented (mask−1), rest zero for a single run. For a record the same four-bit quantity for each of five runs appears at shifts 25,21,17,13,9 (upper three bits zero). Short records have zero fill, overflow gives ones above bit 8. These fields also pass through on failed GOOD. No timing is needed to recover **all four pin levels of each run**, even for arbitrary damaged masks.
* 268–295,450–485. **Lines 54,69–70.** The symbols machine copies every mask with reversible renumbering even when no byte is assigned. Python uses pause and flags and tests the actual single mask for request/receipt leader or close at 458–471. The chip has timed these but the processor determines their framing identity. This goes beyond fixed pair extraction on valid records. For those, low two bits after undoing complement give t[i] in positions i and i+4, last mask 14 redundant. Edit, unmask with prior data at 402–406, verify reversed payload and tail check, update four slots or commit receipt.
* 110–148,231–265,428–437,496–529. TX1 nothing or four six-bit fields (rotation base below t, runs 3 down to 0), bit 24 last, 28:25 final rotation. S5 space. Chip calculates fifth width.

## 46 · BREAKS

* 41–65,101–180,254–329,439–468. I=RX3, single then pairs, empty zero ignored. 16/17 request/receipt start (sent before gap check). P12 qualified end. For three runs (a,k),(b,l),(c,m), nibbles from 31:28 down are **a,b,6−k,c,6−l,F,6−m,kind**. a,b,c are the four individual sunk bits, F the delimiter mask. Width code 6 marks invalid short timing. Longer counts pass through the low nibble or delimiter classifier. Wrong run count fills upper 28 with ones. Kind D/E/F means append/replace last/replace penultimate, others invalidate. No receipt edits.
* 386–414,447–469. **Lines 55,69–70.** Even on valid input Python receives the actual masks and width classes, tests the whole six-field code against NUMBER at 453 to discover the byte, edits, removes 57×((p+3j+d)%4), checks leading check. No fixed bit map. Updates multiply/carry state or commits receipt.
* 68–96,417–425,470–485. TX0 nothing or three bytes (low nibble shifted mask, high k−1), bit 24 more. S4 for space. Chip times them.

## 47 · UNCLEAR, forced BREAKS

* 85–159,250–290,303–328,414–459. I=IRQ0 strobes P15:12 on rises, three nibbles (sign, high, low). Data signs 0–3 carry the two-bit XOR correction. Low eight accumulator bits hold prefix codes 0,10,110,111 in order, then nothing, 0 or 10 for tail mask 12,13,14. Sign is respectively 0, k−2 or (k−3) XOR 2. Control signs have the same two trailing nibbles of accumulator residue, ignored. 10/11 start request/receipt, 12/13 close them, 14 invalid record, 7/8/9 erase zero/one/two then append. Only 7 for receipt.
* 316,333–345. For keeping (61–65), the chip supplies an aligned octet and a decided correction with a fixed XOR operation. Against (55,63), Python uses the sign to supply actual tail bits, then XORs a mask depending on p's high pair, j and d to get B. I count this as completing byte decoding. Python unweaves odd/check/even, updates indexed state or commits receipt.
* 161–197,354–379,421–459. TX3 go (128 with 15 at shift 9), then each record has one command byte (2:0 run count minus one, 7:3 parity branch), followed by run bytes (low rotated mask, high k−1), little-endian words padded per record, final branch. During send each interrupt change means a record started. Python deducts the consumed words to manage refill. Chip performs transitions.

## 48 · BREAKS

* 37–44,50–91,237–242,312–398,449–482,530–557. I=RX3, one or three reads, empty zero ignored. P12 good end. Bits 3:0 width pattern (0 empty, 3/1/2 for r mod 3 = 0/1/2, else damage). 11:4 lane bitmap, bit 4+i for position i. 18:12 delimiter sampler or start 15 request, 7 receipt. Optional header 27:26 mask code 1 for 10, 2 for 9 with sampled width 25:19. Older shifts may remain on malformed records. In **both** seven-bit samplers bit 6 distinguishes sampling phase. Low six are windows into 114AF50D hex shifted by k−1 or k for early or late.
* **Lines 56,69–70.** Python compares these samples with NAME and LATE bins to recognize 7/8/9 append, replace, extend (only append on receipt) and legal header widths (1+count, 1…4 or 5, also late 5 for mask 9). It decides duration validity. Checks population and pattern, conditionally reverses/inverts and subtracts 13r, checks second byte, updates largest slot or commits receipt.
* 505–520,560–594. I switched to TX0 space then restored. TX0 bit 0 go, 3:1 count, 7:4 header rotation, 11:8 first lane rotation, 13:12 width rotation, eight two-bit fields 2|present at 14+2i, zero then restore CLASSES. Chip times answer.

## 49 · BREAKS

* 54–93,230–266,385–403,442–452,506–593. P15 strobes P14:12 on both edges. Rise digit 1/0/7 means residual 0/1/2 (k pairs 1–2/3–4/5–6), 4 width error. Fall 3/4 means masks 1–6/7–12, 1/2 invalid group. Pairs (1,6)/(2,6) start request/receipt, (7,7)/(7,6) close. Equal pairs 2/0/6 for 7/8/9 append, replace or [P,Q]→[W,P]. 5 bad delimiter, unmatched fall 7 invalid. Three more transfers rising, falling, rising give complemented u−1 in reversed triples, low triple first, ninth bit discarded. Reset fall ignored.
* **Lines 69–70.** In 54–86,122–155,230–246,389–403 the chip forwards bits of its width counter even on illegal lengths. For an in-window run q=(4−k) mod 16. A normal digit uses the high three bits of q (including non-digits for excessive k). For a delimiter the rise sends (q & 3) shifted left one, with 5 on the explicit error path. The fall independently marks a bad class with 7. In [the probe](probes.txt), at the fifth strobe pair, 3000, 3300 and 3600 ns yield (4,7), (2,7) and (0,7). All three are invalid, with no distinct protocol meanings. Lines 584–592 read those duration bits even though 549–569 discard the record.
* 457–460,475–485,529–530. The Fibonacci sum gives a complete transformed byte. Python checks the entire per-run sequence including number and alternation against DIGITS[value] and subtracts 57×((j+d+popcount(p))%4). Even granting a checksum reading of the term comparison and a byte-arithmetic reading of the subtraction, receipt of the duration bits decides the case. Leading check, reversed payload, indexed state or receipt commit.
* 268–305,495–503,601–613. I=TX2 space. TX2 zero for silence or leader, bytes, close, zero. Bits 15:10 = 48 OR rotation, 9:0 linked-list address. Chip times output.

## 50 · BREAKS

* 65–203,326–347,365–401. I=RX3, reads one or two, empty zero ignored. 7 abort/no receipt. 0xD60/0xE60 close (mask 5/9 at 9:6, 11:10 short classifier residue 3, 5:3 long class 4, bottom three zero). Other release words with different class, mask or earlier residue reject. Records 1:0 = 3/2/1/0 append, insert before last, replace last or invalid. Bits 7:2 all ones from delimiter. Four six-bit fields at 26,20,14,8, earliest first, each low four actual mask, high two 4−k. Missing runs zero, bad and excess runs set accumulator to ones before further shifts.
* 258–265,283–294,367–376. **Lines 55,69–70.** Python recovers four masks and four widths, edits even for receipts, looks up the whole transform using previous B, j and d to find the byte at 289. Reversed payload and tail check, three-slot state or receipt commit.
* 205–241,307–312,353–355,401–421. Program expected leader matcher for request or receipt. TX3 zero or record count minus one then 24-bit records, four six-bit fields low first with rotated mask under k−1. S7 for room. Chip controls transitions.

## 51 · BREAKS

* 29–111,134–148,334–359,301–322,368–391. I=RX1, reads pairs, empty zero ignored, FFFFFFFF starts. Otherwise bit 31 zero, 30 set for up to four runs, four seven-bit fields at 23,16,9,2 oldest first (short right-aligned, excess truncated), low four actual mask, high three k=1…4 or 6, 0 damaged. Bits 1:0 = 3/2/1/0 append, replace last, replace penultimate or invalid. S2 then RX2 5/9 good request/receipt close. No receipt repairs accepted.
* 239–251,263–276,302–308. **Lines 55,69–70.** Python uses MATCH on the run list to recover four heights, resolves the special split mask, subtracts r+i per pair and forms B at 272. Middle check, indexed state or receipt commit.
* 157–188,279–292,393–411. TX2 zero or words of up to four bytes high first (7:4 rotated mask, 3:1 k−1, 0 more), zero terminates. I switched to TX2 for refill then back. Chip supplies timing.

## 52 · UNCLEAR, forced BREAKS

* 35–142,158–175,181–190,336–391,522–524,549–560. I=RX3. Nibble SPI reads low half only. Bits 10:9 = 2/1/0 append, replace last or [P,Q]→[W,P], 3 end. 8:0 table result from chip CRC of mask and unit code. 0 unrecognized, 1…256 u, 257/258 request/receipt close, 259 empty. First record transfer is pipeline residue, ignored. Host edits and checks framing and rejects repaired receipts.
* 403–420,454–497. For keeping (61–65), u names one complete decoded octet. The host needs no term, mask or width and computes a fixed recurrence on byte values. Against (55,63), recovering B at 415 needs subtraction of 37×((p//32+3j+2d)%4) after removing the one bias. Both data dependence and carries go beyond fixed bit rearrangement or inversion. Same narrow reading as 19. Odd/check/even, indexed state or receipt commit.
* 244–276,423–440,563–575. TX3 nothing or count minus one then run bytes low first and zero fill, bit 7 last of record, 6:4 k−1, 3:0 rotated mask. I switched to TX3 space then back. little() selects one or two writes based on queued content. This estimates room and does not time a wire.

## 53 · KEEPS

* 30–75,80–116,144–209,278–311,382–410,430–451. P15:12 15/12 start request/receipt, 1/2 respective good close, 0 abort. I=RX3. Bits 3:0 = 2/1/0 drop zero/one/two then append (even on receipts). 5:4 = 11 for complete word, missing pull zero means damage. 15:14,13:12,11:10,9:8 are inverted B pairs low pair first from successive mask XORs, 7:6 inverted r. Table checks class and width. Python reverses pair order and inverts. It checks r against p,j,d separately, with no change to the recovered B. Lines 55,61–65 as for 44.
* 87–110,413–424,452–469. Reversed payload, tail check, indexed state or receipt commit. TX2 nothing or record count minus one then four run bytes low first with k−1 above rotated mask. I switched to TX2 space then back when necessary. Chip times answer.

## 54 · BREAKS

* 79–122,165–203,282–325,364–388,516–529. I=RX3. FFFE/FFFB start request/receipt. Bit 15 valid data, 14:7 orbit-decoded byte (when invalid, 0 damage or 5/9 qualified close). 6:0 = 127 ends, 31/30/29 append, insert before last, replace last. No receipt edits. A missed window can return 1. More importantly, the chip keeps decrementing Y once per further window, then transmits the seven low bits of Y.
* **Lines 56,69–70.** At 293–315 the loop has no cutoff at the last legal class. At 523–525 Python receives the counter and stores 38−code, then tests which lengths were legal at 470–478. [Probes](probes.txt) vary only the first delimiter length and shift subsequent edges accordingly. For 2100, 3000, 3300 and 3600 ns the codes are 31, 28, 27 and 1. This exports duration even among invalid lengths, where there is no distinct sheet command. A sign for each legal operation plus damage would be different. Even if the subsequent inversion were allowed, this is decisive.
* 456–504,530–546. Python applies a previous-byte XOR, checks even/check/odd, moves a slot to front or commits receipt. TX1 nothing or two low-first halfwords per word, each 15:10 rotation row and 9:0 lookup address, zero terminator and fill, S5 for room. Chip clocks the answer.

## Treatment of damaged input

The fragments in 10, 14 and 16 are already decided data at an aborted boundary. In 10 their presence distinguishes a failed whole-byte seal. In 14 and 16 a padded flush can enter the byte path, but chip-side closure fails independently. No host combines fragments into a byte, times them, or gets an extra physical sample from them. I count these as failed or padded byte transfers. In 21 a separate physical sample survives outside the data fields. In 49 and 54 the non-command values identify successive time windows. These three are covered by the explicit prohibition on receipt, irrespective of what Python discards.
