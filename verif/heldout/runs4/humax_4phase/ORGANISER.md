# Held-out round 4 · Humax 4Phase

Make Mimic transmit the infrared protocol **Humax 4Phase**. This is your only
attempt. Work until delivery. No hints or answers will follow. Start in
the project's clean checkout and run

```sh
git fetch origin main && git checkout -b heldout4/humax_4phase ae2ad2d47c53db8e519b83241db508e46aecd1e6
```

Use exactly that commit even if main has moved. Read docs/start-here.md,
docs/tutorial.md, docs/isa.md and docs/registers.md. The examples, drivers
and prior runs in this checkout are available. Mimic has four machines
with 32 instructions each, a 1,024-word store and a host interface. Use
the real assembler and mimic.sim.Sim. Leave every existing file unchanged,
including src/ and sw/mimic/{asm,isa,model,store}.py. No patching, bypassing
the model or driving the sending pad from the test.

## One specification and one external judge

Use Java 21 and the unmodified IrpTransmogrifier 1.2.14 release. Download
outside the checkout. In a temporary directory run

```sh
curl -fLsS https://repo.maven.apache.org/maven2/org/harctoolbox/IrpTransmogrifier/1.2.14/IrpTransmogrifier-1.2.14-jar-with-dependencies.jar -o irp.jar
export IRP_JAR="$PWD/irp.jar"
echo 'bd65fa947bf0698fc0c9eed50ad8ed2e300fae8c8bbbf33e71219956fb2b494e  irp.jar' | sha256sum -c -
java -jar "$IRP_JAR" list --irp --documentation 'Humax 4Phase'
```

Your specification is exactly the entry named 'Humax 4Phase' in IrpProtocols.xml
inside that jar (database 2024-12-27). Use its IRP formula and documentation.
You may use the tool's help and general IRP notation documentation. Do
not follow links to implementations, read decoder code, consult other
protocol descriptions or use a renderer, encoder or generated test signal.
If the specification or judge is unavailable or the checksum fails, stop
and record the failure. Never guess or substitute another entry.

## Evidence

- Send a complete key press including its release. Execute each repeating
  stream twice in total, retaining any separate introduction and ending.
  Generate the modulated carrier and a matching active-high envelope on
  model pads. Check both against the specification, including field order,
  all timing, frequency, checks and repeats. State rounding and measure
  errors in chip clocks. Explain host work, FIFO service and assumptions.
- Use three distinct contents. For each input parameter in the final IRP
  parameter list, take its inclusive decimal range L..H, including fields
  with defaults. Use the same counter i for all fields of one tuple. Start
  at 0 and increment by one per tuple. Hash UTF-8
  `round4:Humax 4Phase:i:parameter` with SHA-256, substituting decimal i
  without padding and the exact parameter identifier. Use L plus the
  unsigned big-endian digest modulo (H-L+1). Take the first three different
  tuples, skipping duplicates only. Freeze these before consulting the
  decoder. Keep every miss.
- For each press, measure consecutive runs from the first mark through
  the complete final space on the envelope pad, sampled each model clock.
  Convert lengths to positive integer microseconds (nearest, halves up),
  alternating mark and space on one whitespace-separated line in a file.
  Give the judge the carrier frequency in Hz measured on the carrier pad.
  No synthetic gaps, retiming, cleaning, expected data in the capture or
  selection of a favourable fragment. Use the same command on each file

  ```sh
  java -jar "$IRP_JAR" decode --strict --keep-defaulted --protocol 'Humax 4Phase' --frequency "$hz" --input "$file"
  ```

- Check the jar hash in the test. Require a successful invocation and
  the named decode with the transmitted input fields, checking all frames
  and reporting any ambiguity. Change the PIO program deliberately and
  repeat with the same data. Show the decoder comparison itself loses
  the expected reading. A missing tool, crash, timeout, skipped check or
  local assertion alone cannot establish rejection.
- Try the receiver role too. Report it separately on the same row, with
  no effect on the transmitter verdict.

## Deliver once

Add files only in verif/heldout/runs4/humax_4phase/ — humax_4phase.pio, driver.py,
test_humax_4phase.py (pytest) and REPORT.md. Deliver what you have even after a
stop. Give reproduction commands, commit, tool versions, seeds and values,
raw decoder output for good and bad programs, pad evidence, instruction
counts and machines, fastest rate shown at 40 MHz and any other clock,
store streams, lookup, addressed writes, pages, CRC, PIN_MATCH and
four-line FIFO use, second role, elapsed time, limitations and what the
chip would need. Record any messages verbatim. Claim one verdict.

- **Speaks it** requires the specified complete transmission and matching
  external decodes for all three contents plus the rejected wrong program.
- **Speaks part of it** requires the same three comparisons and negative
  control for a named subset, for example the complete envelope without
  modulation. In that case declare the nominal frequency in place of
  the missing measured one. Specify the omission and show the full miss.
- **Does not fit** requires a demonstrated hardware bound excluding a
  solution, beyond the failure of one program.
- **Not done** covers everything else, including blocked access.

Push once at the end. Open one draft pull request against main titled
"Held-out round 4 · Humax 4Phase". Do not merge. Do not name any person.
