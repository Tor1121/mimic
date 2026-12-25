# How the memory's power connections are checked, in two steps

**The layout we submit was made with LibreLane 3.1.0. The checks that read
the memory's outline are then repeated on that same layout with 3.1.0.dev4,
using the foundry's own outline file, unmodified. A build passes only if
both agree.** Nothing is placed or routed again.

## Why one tool version is not enough

A *LEF* is an outline of a block: where its pins are, and where other wires
must stay away. The layout itself is the *GDS*.

The foundry's LEF of the SRAM marks a band of Metal4 across the block as
occupied. In a few places the band has nothing in it. Our power stripes
cross the block there.

- **3.1.0** takes the whole band for metal. Its power-grid check reports a
  short in each empty gap and stops, although there is no metal to touch.
- **3.1.0.dev4** does not have this false alarm.

The competition's organisers allowed us to keep the 3.1.0 layout and repeat
the checks with dev4 (their answer to our question, December 25). Their
conditions are the five rows at the end of this page.

## Step 1: during the build, with 3.1.0

Placement, routing and writing the GDS use the foundry's LEF. Only three
steps read something else: the power-grid check, the voltage-drop report
and the extraction of the circuit from the layout.

**What is different in the check-only LEF.** The step makes a temporary
copy and cuts the empty gaps out of the Metal4 band. Pins and everything
else stay as they are. Before it cuts, [the script](../flow/trim_macro_lef.py)
looks at the foundry's GDS and refuses if there is any metal in a gap. The
copy is used by those three steps and is not part of the submission.

## Step 2: after the build, with 3.1.0.dev4

The `dev4` job in [gds.yaml](../.github/workflows/gds.yaml) takes the
finished layout and the foundry's LEF. It runs:

1. the power-grid check,
2. the voltage-drop report,
3. the extraction of the circuit from the layout,
4. the comparison of that circuit with the netlist (LVS).

[The last step of the job](../flow/recheck.py) fails unless there is no
violation, no LVS difference, every shape of both supplies is connected,
the version was 3.1.0.dev4, and the LEF is the foundry's file by its hash.

**One message remains, and is expected.** The extraction still lists an
“illegal overlap” wherever a stripe crosses a gap. We do not ignore the
list. [A script](../verif/layout/macro_supply.py) compares each entry with
the real shapes of the memory's GDS and fails if one touches metal.

## The outline of our own chip

Tiny Tapeout connects our chip by a LEF too, the one in our submission. The
`pins` job compares it with the submitted GDS
([lef_pins.py](../verif/layout/lef_pins.py)): the same pin areas on every
layer, metal under each pin, the right label on it, and each supply pin on a
wire of that supply. The job then tries two wrong copies, one with a stripe
moved by 5 nm and one with two stripes exchanged. It must refuse both.

## The conditions, and where each is checked

| Condition | Where |
| --- | --- |
| The hosted `ttihp27a` precheck passes on the submitted GDS | Checked by hand at submission. The `precheck` job runs Tiny Tapeout's precheck in every build |
| The power pins in our LEF match that GDS | `pins` job |
| The method and the check-only LEF are explained | This page |
| The dev4 reports are in the repository | [The reports](../flow/reports/dev4-51821489180) of this build |
| Overlaps lie only in the empty Metal4 gaps | `dev4` and `supply` jobs |

## The result

For the [build of this source](https://github.com/Tor1121/mimic/actions/runs/51821489180)
both jobs [passed](https://github.com/Tor1121/mimic/actions/runs/51855436394).
They ran on its finished layout, after the build. There was no violation and
no LVS difference. The extraction listed 24 overlaps, all over empty space.
The worst voltage drop was 0.30 mV. The jobs run in every build from here on.
