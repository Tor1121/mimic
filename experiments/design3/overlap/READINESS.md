# When can a USB poll get DATA?

For [CheckedUDP](checked_udp.py), allow **7,439 clocks** after the
receiver requests its verdict page. If that request occurs by sample
3,000, a poll launched at sample 12,000 has **1,561 spare clocks**
(about 32.5 µs at 48 MHz). This is a conservative calculation for one
initial publication. A poll earlier than publication can get NAK.

The [calculator](readiness.py) reads the assembled programs. The
[tests](check_readiness.py) pin the instruction image and check the
polling and stuffing bounds. Use the staged model from the
[main instructions](README.md).

```sh
chip="$PWD/../design3-trial"
export PYTHONPATH="$chip/sw"
lab=experiments/design3/overlap
python3 -B "$lab/readiness.py"
python3 -B "$lab/demo.py" checked --report 000004007fffffc0 --vcd /tmp/checked.vcd
python3 -B "$lab/readiness.py" --vcd /tmp/checked.vcd
```

## Conditions

* Use the tested register settings and one tick per clock. Begin
  fully armed on receive page 0 and verification page 9. Begin with
  the RX and TX queues on both links empty. No previous report,
  competing memory operation, pin remapping or SPI access.
* Receive one complete 60-byte body and four FCS bytes. The hardware
  must decode each bit correctly. Assume a valid frame of this flow,
  with its required nonzero UDP checksum, any IP ID and any eight
  report bytes. Keep the input idle afterward. The calculation starts
  from the decoded words, so line acquisition, electrical tolerance
  and arbitrary changes of the receive rate need separate checks.
* Without FIFO backpressure the first fifteen PUSH instructions
  must be spaced by at least 117 clocks. Let F be the clock on
  which machine 0 executes SET PINS, 5 after its last-bit timeout.
  The bound is relative to F. The absolute 12,000-clock example also
  assumes F ≤ 3,000.
* The result is availability of a complete packet at IRQ6. The next
  addressed IN still needs an idle USB bus and a working peer. Empty
  polls use neither linked queue. A retry, ACK and rearming for
  another frame have separate costs.

## Space for all fifteen words

A PUSH writes machine 0's RX FIFO. On the next clock TXLINK transfers
the 32-bit word into machine 1's four-entry TX FIFO if space permits.
Number the words 0 through 14. Let Aᵢ be the first visible clock in TX,
two after PUSH, and Dᵢ the first clock when PULL has freed that slot.
With minimum spacing S, a sufficient condition for the next TXLINK
transfer using the same slot to encounter no delay is

```text
Dᵢ − Aᵢ ≤ 4S − 1       for i = 0..10
```

This argument uses no spare buffering in RX. After removing word 10,
even a stalled verifier has room for all four later arrivals. Until
then machine 1 is the sole page requester.
Each [uncontended swap](../../../sw/tests/test_store.py#L64-L78)
takes 100 clocks from SET through the start of the new page. Charge
a full 100 in addition to the instruction itself.

The first 16 instructions construct a comparison value. A nonempty
queue costs MOV STATUS, JMP and PULL. A waiting loop checks every
six clocks, so the delay if already waiting is at most five plus
three. This gives the following recurrence for an upper bound Lᵢ
on Dᵢ − Aᵢ. It also covers unequal arrival intervals.

```text
L₀ = max(8, 16 + 3) = 19
Lᵢ₊₁ = max(8, Lᵢ + Cᵢ − S)
C = [126, 126, 126, 120, 502, 111, 131, 126, 126, 120]
```

C counts the remaining instructions on a page, the swaps, and the
prefix plus three instructions on the next consumer page. Counting
both sides of a forward branch is conservative. The 502-clock case
is the IP identification. It includes two intermediate pages with
four nibble subtractions, each at most 12 + 2 × 15 + 1 clocks. The
extra decrement accounts for borrow in one's-complement arithmetic.

| S | Worst Lᵢ | 4S − 1 − worst Lᵢ |
| ---: | ---: | ---: |
| 116 | 473 | −10 |
| 117 | 463 | 4 |
| 153 | 357 | 254 |

The negative value means the calculation no longer guarantees space.
It does not demonstrate a dropped word or a different supported rate.

## Time after F

At F the first eleven words have been removed and all later ones
have arrived. Charge the remaining work as if it all started at F.
Serialize even independent actions on the two machines.

| Charged work | Clocks |
| --- | ---: |
| Fifteen swaps at 100 each | 1,500 |
| Other verifier instructions | 126 |
| Ten variable UDP byte subtractions | 4,888 |
| Receiver verdict, USB CRC16 and three outgoing words | 211 |
| NRZI encoder through publication | 661 |
| IRQ observation and handoff allowance | 53 |
| **Total** | **7,439** |

* **Swaps.** Machine 1 goes from page 21 through 31 then to 3.
  Machine 0 follows 0, 5, 1 or 6, 7, 8. The store serializes
  competing requests. Each request occurs once. There are no other
  clients. Further swaps for the handshake begin after publication.
* **Verifier.** Count the suffix after the PULL on page 21 and every
  instruction on 22 through 31, replacing the ten subtraction blocks
  with their separate bound. Even a partly completed empty-queue
  poll needs at most eight clocks once data is present. Its code
  already contributes nine. The [checksum calculation](README.md#unmirrored-application-replies)
  bounds the sum of the ten bytes by 2,379. This gives
  10 × 13 + 2 × 2,379 = 4,888.
* **Sender.** Charge the request at F, all of page 5, the longer of
  pages 1 and 6 and page 7. Each of the two loops for 32 payload
  bits adds 31 more iterations of two instructions. The three
  outgoing words fit the now empty four-entry queue.
* **Encoding.** SYNC and either DATA PID end with at most two
  consecutive ones and require no stuffing themselves. Across the
  remaining 80 bits, including the CRC, at most 13 stuffed zeros
  are needed. Machine 1 uses six ticks per raw bit and three per
  inserted zero. WAIT, SET, three PULLs, end-of-word tests and exit
  cost twelve clocks, then 34 for padding and publication. Its 96
  raw symbols, zero through 13 extra and 16 pad pairs always push
  exactly seven words into the eight-entry transmit queue. TXLINK
  has a clock to transfer the last input word before IRQ3 is seen
  and a clock for the last padded word before IRQ6 is seen.
* **Handoffs.** Once a verdict flag rises, the corresponding status
  loop tests every four clocks. Charge eight extra clocks for each
  of the two loops. Allow a full 36-clock watchdog interval for the
  encoder's WAIT IRQ 3, which restarts at its first instruction.
  The sender leaves this level asserted for the encoder to consume.
  Charge one more clock to observe IRQ6.

## Compare with recorded traffic

On the C2 replay of the command above the three successive phases
all had a minimum inter-word spacing of 153 clocks. No PUSH stalled.
Times here are relative to the start of each phase. The program
counters in the VCD are cycle-model observations. The replay checks
the pins, enables and reads on every clock.

| Input | F | First publication | Margin to 12,000 |
| --- | ---: | ---: | ---: |
| `000004007fffffc0` | 2,800 | 6,651 | 5,349 |
| Damaged UDP, good FCS | 2,800 | None | — |
| `555551552aaaaa95` | 2,801 | 6,712 | 5,288 |

The first report was published again at 18,059 after a missed ACK.
It had to retain its original DATA0 PID. The final report used DATA1.
