# Four independent CRC-16 checks

All four machines can check their own Modbus line at once. Each
machine saves only the final 16-bit remainder per frame. The host
can leave the four lines alone for **eight frames each**. A zero
remainder means the frame passed the checksum. The chip cannot
recover the payload from this recording.

This mode uses the [31-instruction program](../line_crc/second.pio)
on each machine. There are no new registers. The hardware CRC unit
and the store are idle. To keep the message bytes on two lines,
use [the two-line reader](../line_crc) instead.

## Use

Start with idle lines after reset. Supply a list of input pad numbers
and chip clocks per bit. These four settings assume 48 MHz.

```python
from monitors import Monitors

monitor = Monitors(host, [(4, 5000), (5, 2500), (6, 5000), (7, 2500)])
results = monitor.poll()
```

The result is a list of lists in the order of the pads. Each inner
list holds all the remainders taken from that queue, oldest first.
An overrun raises an exception. Reset before starting again.
The caller cannot infer timing or match frames between lines by
looking only at queue order.

## Check

Run from the repository root on either chip. Set `chip` to the
absolute path of the checkout under test.

```sh
lab="$PWD/experiments/design2"
make -C "$chip/verif/replay"
(
    cd "$chip/sw" || exit 1
    export PYTHONPATH="$lab/monitor:$lab/line_crc:.:tests"
    python3 -m pytest -q "$lab/monitor/watch_lines.py"
    PYTHONPATH="../verif/replay:$PYTHONPATH" python3 -m pytest -q -p recorder "$lab/monitor/watch_lines.py"
)
```

The [test](watch_lines.py) compares every result with an independent
calculation. It runs the four lines together and with four bit times.
It also checks four simultaneous 256-byte frames and the overrun on
a ninth unread result. See [the recording totals](results.json).

[The pin test](monitor_pins.py) loads the four machines from a host
on the SPI port. Four independent clocks drive four request streams
with deliberate checksum errors. The host checks every result, then
leaves too many results unread and checks that it gets an error.

```sh
(
    cd "$chip/test" || exit 1
    PYTHONPATH="$lab/monitor:$lab/line_crc:../sw/tests" make WAVES=0 COCOTB_TEST_MODULES=monitor_pins
)
```

To use the routed circuit put its final netlist at
`test/gate_level_netlist.v` and add `GATES=yes` to make.
[These results](pins.json) have no gate delays. A checksum alone
cannot establish that the framing or the contents are correct.
