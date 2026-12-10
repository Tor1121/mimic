# Messages from the organising session to this run

Everything the organising session told this run beyond the brief
(`verif/heldout/BRIEF.md`) is on this page, word for word. The same text
went to all eight runs, with only the protocol's own lines different.

## 1. The assignment (with the brief, at the start)

- Protocol: sigrok decoder `xy2-100`.
- Your copy of the repository: `/tmp/wa34b1b28/mimic`. It is the frozen commit
  099f9cd384. Work only inside it. Other copies of the repository, and
  other things, are on this computer: they are out of bounds, and so are
  memory, past conversations and project documents. Do not use them.
- The specification: the one line of `verif/heldout/specs.tsv` for this
  protocol, given to you in the same message. Read it from the web at that
  address (a long document comes in parts). Do not use other descriptions of
  the protocol.
- Time: 90 minutes from your first command. Run `date -u` first and write
  the time at the top of your report; write the time again at the end.

## 2. Tools (a relay about the tools, not about the chip)

- The judge is sigrok-cli with the decoders at the commit the round names
  (71f4514), which is not the version the system's package has. Before any
  sigrok command, in every shell:
  `export SIGROKDECODE_DIR=/tmp/sigrok_src/lsd/decoders LD_LIBRARY_PATH=/tmp/sigrok_judge`
  You may run the decoders there. You may not read the files there.
- Python: run tests from the `sw` directory of your copy
  (`cd sw && python3 -m pytest -q <file>`); `mimic` is importable from there.
  For a test file that lives in `verif/heldout/runs/xy2-100/`, put `sw` and
  `sw/tests` on `sys.path` yourself.
- A shell command may run for ten minutes at the most.
- Two of the repository's own tests in `sw/tests/test_sigrok.py` fail with
  these newer decoders (the DMX512 decoder renamed a channel). That is
  known and has nothing to do with your protocol.

## 3. After the start

No message went to this run after it started, and it asked none.

Two things, both the organiser's to answer for.

The specification could not be read. The address named for this run
refused the run's web fetch every time ("Access Denied"). The organiser
had opened the other seven specifications before naming them and not this
one. The run says what it did then: it wrote from what it already knew.

The run's own tool for writing files refused `REPORT.md`. The run handed
the report over as its last message, and the organiser saved that message
under this name, word for word. The other three files are the run's own.
