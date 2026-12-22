# One-chip return path

## December 22, 12:44 UTC. Ranked before writing the program

1. Change eight USB bytes and independently choose a network answer
   after loading **one** device. Check an actual IN, DATA0 and ACK,
   UDP request and reply, OUT, different DATA0 and ACK. Require both
   nonzero UDP checksums, IPv4 header checksums, Ethernet FCS and USB
   CRCs. Keep both directions on the same USB pair. Require no SPI
   traffic. Reject damaged data even with fresh Ethernet FCS, missing
   ACK, stale data and wrong replies. Try one transfer first.
2. If this fits, repeat the exchange without reloading. Require both
   DATA toggles to follow acceptance. Budget the rest of the store
   and a slower poll rate. Never replay a stale answer after a loss.
3. If either direction needs host intervention, keep the two original
   demos separate and report why. Combining their images would use
   1,600 of 1,024 words. Changing the shared coding mode over SPI
   during a transaction fails the first goal.

No RTL change. Budget all four machines, 165 waveform words and
10–14 pages for the base exchange. Allow another 11 pages of 32 words
each to compare the entire reply header. SM0 guards USB runs then
receives Ethernet. SM1 checks USB, inspects the reply, encodes USB
DATA and checks the last ACK. SM2 drives both USB transactions and
creates the Ethernet tail. SM3 sends a stream of half symbols. Measure
the ACK and preamble overlap. The single CRC register still takes turns.

Start with a fixed IPv4 flow on an isolated link and a preconfigured
full-speed endpoint. Enable both line modes. The Manchester receiver
feeds only SM0. Its unused raw pair at 28 and 29 stays low to reset
its stuffing count. SM1 should still decode USB NRZI. Emit USB symbols
as raw two-bit writes. Try a fixed word and inverse in the request
prefix that restore the initial CRC32 register. They contribute a
constant to the UDP checksum. Both Ethernet directions can then share
one all-ones bank, leaving the other for USB CRC16.

Check bytes and pins independently of the program. Compare model
inputs, outputs, enables and status reads with compiled RTL. Test
faults at every transfer stage. Record a setup digest and a paired
pin recording. No board or general-purpose network claim.

## Assembly and budget

* The SDK assembler rejected the label `next`. It is a reserved
  token. Use `more` for that local jump.
* Optional three-bit side-set on SM1 left one delay bit where the
  USB receiver requires two. Put CRC16 in bank A instead. SM1 now
  needs just the enable bit. SM0 retains three control bits on
  side-set and SM2 controls the full bank selection through SET.
* Both assemblers matched all 14 source programs. SM1 uses all 32
  positions on first receive. USB OUT also fills one page. The
  Ethernet watchdog vector and the ACK watchdog vector are at
  instruction 29 on SM0 and 28 on SM1. Use one jump in SM0's
  initial image to share its vector with the later receiver.
* The linked queues have room for the two OUT token words and
  seven DATA words if SM2 removes one word into Y ahead of time.
  This avoids rebuilding two constants on SM2. Budget 21 program
  pages, including 11 header comparisons, and 165 waveform words.
  The return format uses a fixed IP ID and the same complement rule
  as the request. Check each fixed header word before releasing DATA.
* The generated four marker bytes `0413ad49` and their inverse
  `fbec52b6` give a zero CRC32 result for the prefix in the usual
  complemented notation. The first setup then failed at STATUS.
  Only flags 4..7 are selectable. Exchange flags 2 and 4, and
  exchange 0 and 7, leaving the same producers and consumers.
* The corrected 2,148-clock setup reached idle without a drive.
  The first digital transfer sent the correct IN, ACK and Ethernet
  request. The return passed the Ethernet receiver and header checks.
  OUT and its DATA appeared in a single 579-clock drive interval
  starting at 8,018. They need separate EOP releases. Share one EOP
  path for the two packets, branching on the zero dispatch code versus
  the exhausted token counter. SM1 now observes the delayed SE0 on
  the wire to arm its ACK check. Its two page loads put it past
  the OUT token's EOP and before the DATA packet's EOP.
* With separate enables the model passed. The first host ACK
  interval was [576,656). Ethernet TX occupied [578,3748). Its
  payload decoded to `7fc3ff018000a601`. The new Ethernet payload
  `abffffffffffffcd` reached the same USB pair. OUT drove
  [8018,8161), DATA0 drove [8165,8598), the final ACK set IRQ1
  and all queues emptied. Includes 11,520 quiet-host clocks after
  setup. No compiled RTL claim for this first scratch example.

## Before checking the wire record

1. Keep the two intervals separate and shorten the final leading J
   by emptying the OSR during the direction write. Assembly space
   permits four clocks to the first K. Center the final ACK's J
   check. Raise the SM1 wait limit from 61 to 64 to cover the
   16–18 bit response window in both directions. Check the actual
   cutoff including input and program delays.
2. Save input levels at both edges and the two output pairs,
   including disabled samples. Require independent USB, Ethernet,
   IP and UDP decoding, a nonzero UDP checksum and the exact OUT
   payload before final acceptance. Include damage, silence and
   independent changes to either peer. Then check the same tape on
   the proposed RTLs.
3. After this proof try a rearming program before a changing IP
   identification field. A continuous image must fit all pages
   and cannot restart the store's two streams via host writes.
   Budget a lookup sender and a FIFO handoff instead.

## 13:00 UTC. From one exchange to repeated transfers

* The new one-shot model and both C2 and D2 replay simulations
  passed the clean exchange and independent changes to either peer.
  Setup used 2,148 clocks and was byte-identical. The 10,240-clock
  interval from the trigger through the final idle had no bus access.
  Added three reads of IRQ, FLEVEL and PAGE_LOAD. On the first test
  USB and Ethernet drives overlapped on [578,656). Actual first ACK
  K was at 580. The final DATA pair drive is now [8166,8598), with
  four clocks of leading J. The first tape, 12,391 clocks, has SHA256
  `b881021dae1d34ab5dfe9af384cba08c411b679b4ca7fbb157c5123f290fd2c4`.

### Next ranking before programming the repeating version

1. Put several arbitrary exchanges on one USB and Ethernet port.
   After setup, use one pulse per poll. Alternate DATA PID separately
   on the IN and OUT endpoint pairs by toggling the common next
   value only after a completed round. Stop on a fault. No new
   exchange until both operations succeed. Test at least three rounds
   through wrap and include loss of a final ACK. Budget all four
   machines, 21 to 23 code pages, 256 waveform words and 22 expected
   response halfwords. Preserve one-shot as a separate faster choice.
2. If the new access schedule works, try one launch and an internal
   interval, preserving a minimum of 48,000 clocks between INs. A
   free-running counter including SOF would need independent work.
   This follows the repeat test and is conditional on available space.
3. Once repeats work, consider receiving a changing IPv4 ID with a
   computed header checksum. Allow two extra pages on the single
   exchange. Keep the mirror check for a nonzero, valid UDP checksum.
   A local kernel can then answer without a fixed ID. No use of any
   external network.

The store's streams stop on completion and cannot be restarted by
this program. Use the persistent lookup unit instead. Give it to
SM3 and separate writing, reading and comparing in time. Accept 64
new groups of five differential half symbols over the link. Write
them to 960..1023. Then transmit all 256 groups, including the
preloaded 192, by lookup alone. Afterwards, compare the 11 static
header words passed through SM1 and SM2 against 22 halfwords read
from 21..0. An IRQ should let one link word through only after
both halves have been consumed. Check the turn boundaries. Reject
any stale answer, queue collision, missed edge or hidden bus access.
This schedule gives up the single exchange's preamble/ACK overlap.
* Both assemblers accepted the first 14 additional source programs.
  Before loading, inspection found that the inverted lookup counter
  would set bit 26 and write the store on every read. Reverse the
  address layout. Write 63 down to zero explicitly, read the complete
  waveform 255 down to zero, and read the expected response at
  277 down to 256. The comparison queues both lookups before the
  first PULL and still gives the link permission only afterwards.
  Relocate the 21 pages to 9..29. No simulation of the first layout.
* Both assemblers matched the revised programs. The first scratch
  loader import could not find the one-shot source next to its copy
  of the setup module. After placing the source there, setup passed
  in 2,941 model clocks including a 640-clock guard. The three
  pre-encoded IN and ACK words waited in SM2, all pins released.
  The 8-byte marker `2ea95d9ed156a261` now gives a 52-byte request
  prefix. Together with the preamble this occupies 192 store words.
* The first rearming image passed a one-turn model test. After the
  same input, Ethernet enabled on [2195,5285), well after the ACK.
  OUT drove [9511,9654) and DATA0 [9659,10091). The model toggled
  IRQ1 after a correct ACK, reloaded the three constant words and
  finished its last page change at 10,854. FLEVEL = 0x30000 and
  Y = 0x4b800000 on SM1, the header for DATA1. The next check must
  observe that change on the actual pair.
* The one-shot six-case capture passed 74,346 clocks per compiled
  simulator on C2 and D2. Changing only the input changed only the
  request bytes. Changing only the reply changed the USB OUT data
  and left the request unchanged. A damaged USB CRC suppressed both
  ACK and TX. With an invalid UDP checksum and correct FCS, OUT was
  absent. Losing the final ACK left IRQ1 clear. Setup SHA256
  `aa4154c2ee04a30b91c03abcf77c30a195a8ab9d5ed603dc5e239c93453f5735`.
  Combined paired record with two simulator matches per case SHA256
  `63f43ea560292dbe7c41099599fa0637fc851539e6c34935b63148ad7ce29606`.
  A second reconstruction from the compressed replay records matched
  it byte for byte. Re-reading the records and changing six individual
  observations with recalculated digests caught every change.
* Three complete turns at 12,288-clock stress spacing passed C2
  and D2. Replay 39,808 clocks per simulator SHA256
  `63c9981797916476232f7b799640d5c575eae1e1c83c352e66963620e31cb304`.
  Every round had 64 ordered store writes, 256 ordered waveform
  reads, 22 ordered compare reads and 21 page changes. No live bus
  access for 36,864 clocks. The INs and OUTs used DATA0, DATA1,
  DATA0. The next-round programs were loaded at offsets 10,854,
  10,813 and 10,876 in the model. Final IRQ = 2, FLEVEL = 0x30000
  and no pending swap. The repeated program takes turns with no
  simultaneous drive.
