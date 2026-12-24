# Match the SDK order for masked pin setup

When two adjacent pins have to change, their **intermediate levels** can
matter. The original helper issues one SET for up to five adjacent bits.
The RP2040 SDK selects the lowest remaining pin and issues one SET for
that pin alone. The I²C setup uses masked levels and directions on SDA
and SCL. The SPI example uses them on clock and data. Both are in the
pinned example set, `pio/i2c/i2c.pio` lines 104–110 and `pio/spi/spi.pio`
lines 58–59 and 153–154.

The optional [masked helpers](sdk_masked.py) implement the SDK order.
They require no chip change. The old host path retains its original
sequence. For a stopped machine on staged E1 or D2 with `sw` and this
directory on `PYTHONPATH`, use

```python
from mimic.sim import Sim
from sdk_masked import pio_sm_set_pins_with_mask, pio_sm_set_pindirs_with_mask

host = Sim().host
pio_sm_set_pins_with_mask(host, 0, 0xab, 0xff)
pio_sm_set_pindirs_with_mask(host, 0, 0xff, 0xff)
```

Either call accepts the same host used by [the SDK loader](SDK.md).
The first argument after the host is the machine number, then the new
values, then the selection mask. Unselected bits of the values are
irrelevant. Level masks may use the 16 logical pad latches. Direction
masks may use only 0–7. Pin 11 has no PIO level output on the package.
Other host functions can also take over pins. Avoid masks outside the
available range and allow for any configured pad inversion.

## Conditions for using it

Keep the target stopped and idle. Finish any page load and outstanding
instruction first. Keep other machines off the selected pins. Use one
host for enable state, configuration and ownership. The helper rejects
a target marked running by this host or reporting EXEC_STALLED. These
are partial checks. They cannot rule out a pending EXEC child or a
configuration change by another writer.

Each call saves PINCTRL and EXECCTRL, temporarily clears OUT_STICKY,
issues the selected SETs and restores the old mapping followed by the
mode. The new pin writes are one-shot. The **previous held claim is
released**. Restoring sticky mode makes subsequent writes persistent
again. A call with zero mask still clears and restores the mode, as
in the SDK. If an exception interrupts the SETs, the helper attempts
both restorations. It cannot undo an edge already driven or guarantee
restoration after a failed transport.

The SDK clears a bit through an atomic register alias. This interface
writes the saved word with that bit cleared. Both follow the same
single-writer sequence. The transfer spacing depends on the host bus.
Use a PIO program for timing-critical edges.

## Cost and observable sequence

For N selected pins there are two reads and **2N + 3 writes**. These
cover the mode clear, N pairs of temporary mapping and SET, and two
restorations. On the model bus a configuration write takes three clocks.
INSTR and reads take one. The sequence therefore takes 4N + 11 clocks.

For value `ab`, mask `ff` and starting level zero, the predicted byte
after each SET is

| Helper | Bytes in order, hex | Writes | Reads | Model clocks |
| --- | --- | ---: | ---: | ---: |
| SDK order | `01 03 03 0b 0b 2b 2b ab` | 19 | 2 | 43 |
| Original grouping with sticky enabled | `0b ab` | 7 | 2 | 19 |

The final byte agrees. The timing numbers count accesses on the direct
register model. RP2040 processor stores and the chip's SPI protocol have
their own spacing. D2 direct issue changes the pad on the command edge.
The original queue and E1 change it on the following edge.

## Reproduce

Use the [SDK fixture environment](SDK.md#reproduce-the-checks).
In a checkout with `demo` set to this directory, `chip` to the staged E1 or D2
tree and the replay executable built, run

```sh
PYTHONPATH="$demo:$chip/sw:$chip/verif/replay" \
python3 -B -m pytest -q -s -p recorder "$demo/check_sdk_masked.py"
```

The [native reference](masked_reference.py) extracts the two unedited
masked-helper bodies from `src/rp2_common/hardware_pio/pio.c` at
`079c6f39023649b154152db30f1d781e884879bc`, their SET encoder and RP2040
register definitions. A host C stub records the temporary PINCTRL,
EXECCTRL and encoded word at each call to `pio_sm_exec` plus both final
registers. No SDK hardware, timing simulator or board is involved in
that command capture.

[The tests](check_sdk_masked.py) compare these native traces with the
optional helper. Separate digital replays check all intermediate model
and RTL pad values on representative inputs, the old claim's release
against a lower-priority writer and ownership after the next SET.

On D2 and E1 the nine checks passed independently, each over 1,095
replayed clocks and seven chip instances. Each run matched **39,402 C
traces**. That covers the 6,561 possible combinations of keep, clear
or set in one byte for each of two level banks and one direction bank,
with special output bits off or on, plus 36 mixed cases. This covers
the command order. The timing figures above describe model bus cycles
and the matching digital RTL, with no processor or pad-delay measurement.
