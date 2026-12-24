# Offline PIO assembler trials

## 14:49 UTC. Ranked before coding

1. Assemble a single origin-zero RP2040 PIO program in the offline
   viewer without invoking a service. Use explicit tokens, typed
   operands, two passes for labels and bounded integer arguments.
   Preserve required and optional side-set, delays, direction mode
   and both wrap addresses. Reject unsupported syntax with line
   numbers. Budget one plain browser script and no extra RTL.
2. Compare every instruction family, full 32-word pages, comments,
   symbols, side-set boundaries and real short programs against the
   SDK assembler and the candidate Python assembler. Exercise both
   success and rejection paths in Node. Run the same script as a
   standalone browser-style script in a context with no modules.
3. Leave clocking, FIFO settings, pin mapping and other hardware
   choices to the viewer. Do not add host code, outside resources,
   expression evaluation by the JS engine or unsupported extensions.

## 14:50–14:52 UTC. Initial parser and boundary probes

The first Node syntax check and an optional direction side-set program
passed. Its SET including delay and its conditional backward JMP
assembled to FA21 and 0040, also seen in SDK JSON. The SDK includes
the optional enable bit in its side-set size. The viewer needs the
data width alone, so it returns 1 here.

The two references disagree on a few inputs. The SDK rejected a
one-word jump to address 31, duplicate wrap markers, a dangling
wrap target, a raw word under required side-set and a label on the
same line as a raw word. The candidate accepted these. The candidate
also accepts extensions like MOV PINDIRS that SDK v0 rejects. The
SDK accepted an undeclared side 0 that the candidate rejected.
The viewer rejects all these cases. It deliberately also rejects
a zero-width side-set and a comma after an unconditional JMP.
Leading zeroes in decimal 010 mean ten in the SDK.

## 14:53–14:54 UTC. First cross-check

Standalone and CommonJS smoke checks passed with JS string code
generation disabled. All generated valid programs parsed. The
negative suite stopped on the supposed jump beyond the program.
Its shared helper had appended NOP after the trailing label, so the
target actually existed. Moved that case to the explicit end-of-file
fixtures. No parser change.

The second check reached the circular symbols case. The fixture had
only definitions, so the missing-program-body diagnostic on line 1
preceded the desired cycle diagnostic on line 3. Added a NOP to
isolate that error. Moved the reference comparison ahead of the
negative assertions and made the latter report mismatches together.

## 14:56 UTC. Reference and robustness run passed

Ran `nice -n 10 /usr/bin/python3 -BS check.py` with the SDK
`PIOASM` and D2 `sw` on `PYTHONPATH`. The script sends all cases
to the SDK in a single batch of uniquely named programs. Python and
JS assemble one program at a time. All three agreed on 190 programs,
3,896 words, program names, both wrap addresses, side-set width,
optional bit and direction mode. The run used 4.95 CPU seconds
including child processes.

Cases include the README program, all JMP conditions at all addresses,
all shift counts and SET immediates, WAIT polarities, relative IRQs,
MOV transforms, both FIFO operations, all side-set widths with both
pin modes, each delay and side value in both suffix orders, and 96
seeded mixed programs. The JS test also checked 136 expected failure
lines and 4,096 seeded parser probes for a bounded result or a
line-numbered error. Dynamic code generation from strings was
disabled. The module-free smoke check used Node without CommonJS
globals. These are assembly checks and do not test browser layout,
electrical behavior or instruction execution on RTL.

* `assembler.js` SHA-256
  `239f01f88b030b516c985c180ee199c8ebea6be55af3b2c48ad6cf6afbe682f2`
* Canonical output SHA-256
  `43fa8677c98799eeae17b9fbe6079c23ededbb1d01989b3082f0800070197698`
