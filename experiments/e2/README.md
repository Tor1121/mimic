# E2 reproduction

See the [dated notebook](../../docs/e2.md) for the scope of each result.
Use a complete checkout. Keep work directories outside the checkout.
The two patch files preserve their original bytes, including blank diff
context lines. The older design3 variant called e2 is unrelated.

## Digital

Supply the same HDL tools, Python test dependencies, assemblers, board
interpreter and offline decoders as the frozen tests. Set PDK_ROOT to
the dev4 kit. Use a new output directory for each command below.

```sh
set -eu
lab=$PWD/experiments/e2
work=$(mktemp -d)
bash "$lab/checks.sh" "$work/tests"
bash "$lab/area.sh" "$work/tests" "$work/mapped"
```

For only the circuit and proof, run the following from the repository root.

```sh
python3 -B experiments/e2/stage.py "$work/dual"
python3 -B experiments/e2/prove.py
```

The proof reads git objects from staging. The activation witness excludes
a permanently disabled circuit. The random off-domain bench imports the
E1 model and drives E2 sources, including the two new addresses. Run the
unrestricted suite with the E2 model since its random writes can turn the
new hardware on. The full software regression uses E1 expectations with
the E2 executable. Some tests never create a replayable chip, so use the
recorder totals for RTL coverage.

The simultaneous check replays one complete binary trace twice. The
second bench reads the RTL enables, owners and shift signals on every
rising edge. Clocks include setup and readout. Columns in forward.txt
count model register changes, not strobes. Even a shift can leave a
remainder unchanged. The independent RTL strobe count is in coincident.txt.

## Local layout only

Use the pinned support checkout and the unmodified dev4 kit specified
in [the layout notes](../design3/layout/README.md). The build stages
the edge guide patch and calls the existing adapter on the build copy.
The density parameter changes only the initial placement target.

```sh
bash "$lab/build.sh" "$work/pilot" "$support" 50
bash experiments/design3/layout/grid.sh "$work/pilot"
python3 -B experiments/design3/layout/collect.py "$work/pilot"
python3 -B experiments/design3/layout/dev4.py verify "$work/pilot"
```

During a long step, for example 41, save the input state and every
referenced view, with the prior output and resolved configuration.

```sh
python3 -B experiments/e2/checkpoint.py "$work/pilot" 41 "$work/at41"
```

The archive is relative to the trial directory. Restore to the identical
absolute location with the same staged chip, kit and image. Check the
manifest before resuming. A checkpoint is never a completed build.
The independent precheck and physical reviews are still required.
No command here starts a hosted run.
