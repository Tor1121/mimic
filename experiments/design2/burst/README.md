# Capture 30 short Ethernet frames before asking the host to read

Use one machine and the existing 1,024-word store. The [program](burst_rx.pio)
takes the next requested number of frames. The host can leave SPI idle
until the last one has ended. Each record includes the received bytes,
the length and the chip's CRC verdict. A bad frame takes a place too.

Use 40 MHz with the frozen chip, or 48 MHz with the `rxfast` trial.
The clock setting applies to the whole chip. Set up after reset with
a `StoreHost`, a line on input 6, an empty store and no other user of
machine 0, the receive stream, IRQ 5, the line coder or the CRC unit.

```python
from burst import Burst

rx = Burst(host, 6, mhz=40)
rx.arm(30, limit=64)
# Other work can go here.
frames = rx.read()
if frames is not None:
    for frame in frames:
        if frame.good:
            process(frame.raw[:-4])
```

Call `read()` again later if it returns `None`. A sender that goes quiet
can leave a burst unfinished. Use `cancel()` to discard it. Arm again
after reading or cancelling. The example only receives. A physical
link would still need a transmitter for link pulses and a line interface.

## Choosing the size

Set an even limit from 64 through 1,518 bytes including the four bytes
of frame check sequence. Each frame can use up to `limit // 2 + 2`
store words. One word is always reserved for the last zero to fifteen
bits. One more holds the status. The receive stream stops at its end
address and cannot use all 1,024 words because equal addresses mean
stop. The driver requires at most 1,023 words for a burst. An optional
start address lets the reservation cross address 1,023.

| Frames | Maximum bytes each | Words reserved |
| ---: | ---: | ---: |
| 30 | 64 | 1,020 |
| 2 | 1,018 | 1,022 |
| 1 | 1,518 | 761 |

The receiver pushes a word every 16 bits. The watchdog transfers
control to the last few instructions when no bit follows for eight
clocks at 40 MHz or ten at 48 MHz. The first push saves any tail.
The next two instructions put the CRC flag in bit 0 and the remaining
bit count in bits 15 through 2 of the last word. Bit 1 is unused.
The host reads the stream pointer once and walks the records backwards.
No data pattern has to be reserved as a separator.

On the first excess bit the counter wraps. The program waits out the
frame and records all ones for the remaining count. `over` is true,
`good` is false and `raw` holds only the leading bytes up to the limit.
A partial byte is never returned. A frame shorter than 64 bytes, one
with a partial byte or a failed checksum also has `good` false. This
flag checks length, alignment and CRC. It does not validate the contents
of the packet.

## Run the tests

Start at the repository root. Use a fresh path for the receiver worktree.
Run the first block on the frozen chip. Then repeat on the receiver trial.
The same 21 instructions run in both cases.

```sh
lab="$PWD/experiments/design2"
demo="$lab/burst"
verify_burst_receiver() {
    make -C verif/replay &&
    PYTHONPATH="sw:sw/tests:verif/replay" python3 -m pytest -q -p recorder "$demo/exercise.py" &&
    PYTHONPATH="$demo" make -C test COCOTB_TEST_MODULES=burst_pins
}
export BURST_MHZ=40
verify_burst_receiver
python3 "$lab/prepare.py" rxfast ../receiver
cd ../receiver
export BURST_MHZ=48
verify_burst_receiver
```

[The results](checks.json) list the replay clocks per test. The pin
test checks two valid frames with a corrupt one between them. It
drives the receive pad in simulation and reads over SPI. All times
describe digital sampling. They do not include pad or cable delays.
