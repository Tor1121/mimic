# Experiment 3

See the [ranked plan and notebook](../../docs/codex-experiment-3.md).
This branch keeps the original build of record and existing tests unchanged.
The proposed chip is a small [reviewable change](pio/compat.patch) on
top of the [two-feature tree](../design2/candidate_a/identity.json).
Run from the experiment checkout with the repository's tools on PATH.
The staging tool refuses to reuse a destination. It verifies both input
and output identities, including the files outside the RTL.

```sh
lab="$PWD/experiments/design3"
trial="$PWD/../design3-trial"
python3 -B "$lab/stage.py" "$trial"
python3 -B "$lab/prove_off.py"
(
    cd "$trial"
    make lint
    make -C verif/replay
    cd sw
    PYTHONPATH=../verif/replay:. python3 -m pytest -q -p recorder \
        "$lab/pio/test_output_controls.py"
)
```

The candidate is staged in the detached worktree's **index**. Its HEAD
still identifies the original reference. Use `git write-tree` to obtain
the build input, or `git diff --cached` to inspect changes.
[Identity](identity.json) pins the source, complete index and patch.

## Enable the RP2040 output controls

```python
from mimic.host import SMConfig

host.pio_compat()
cfg = SMConfig().set_out_pins(0, 5).set_out_special(True, True, 5)
host.sm_init(1, cfg)
```

With OUT PINS, 6, the five colour bits reach the pins when the sixth bit
is one. Zero drops the write, so another writer can appear on that edge.
The pin latch keeps its value if no writer wins. The enable bit neither
changes the direction latch nor consumes an extra bit. A selector inside
the output window still supplies data. The SDK-style helper takes
`(sticky, has_enable_pin, enable_pin_index)`.

For a register host, write 1 to **0x6a** before programming EXECCTRL.
A reset or clearing bit 0 disables the feature and clears all four sets
of fields. Enable it before writing those fields again. The original
program words, masks and delays stay intact. The block-wide bits are
independent. Set only the ones a program needs.

| Bit | Function when set |
| ---: | --- |
| 0 | Enables EXECCTRL bit 17 OUT_STICKY, bit 18 INLINE_OUT_EN and bits 23…19 OUT_EN_SEL on each machine |
| 1 | Reverses and inverts reserved MOV operation 3 as in the saved silicon observations |
| 2 | Ignores a directly forced instruction's delay, keeping normal program delays |
| 3 | Makes pins 16…31 read zero for programs expecting unconnected inputs. This hides the virtual signals from pin reads, including both match flags |

With all options off, host calls emit their original transfers. In
particular, resetting a never-enabled driver emits no extra control write.
Raw register users should also clear the mode themselves when switching
back to old software without a chip reset.
