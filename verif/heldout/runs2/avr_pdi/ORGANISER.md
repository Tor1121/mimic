# Messages from the organising session to this run

Everything the organising session told this run beyond the brief
(`verif/heldout/BRIEF2.md`) is on this page, word for word. The same text
went to all eight runs, with only the protocol's own lines different.

## 1. At the start (2026-12-11 22:05 UTC)

The run was started with one sentence:

> Your assignment is the file /tmp/r2_prompts/avr_pdi.txt. Read it first, whole, and follow it. It is everything you are given.

That file, whole:

> You are one session of a held-out round. Read `verif/heldout/BRIEF2.md` in your copy of the repository first: it is your brief, and it is the same for every session of the round. What follows is everything else you are given.
> 
> 1. The assignment
> 
> - Protocol: sigrok decoder `avr_pdi`.
> - Your copy of the repository: `/tmp/r2__avr_pdi/mimic`. It is the round's commit 3a98e1a6, whose chip is the frozen one. Work only inside it. Other copies of the repository, and other things, are on this computer: they are out of bounds, and so are memory, past conversations, project documents and the history of this copy in git. Do not use them. Do not start other agents.
> - The specification, which is this protocol's line of `verif/heldout/specs2.tsv`: https://people.ece.cornell.edu/land/courses/ece4760/FinalProjects/s2012/mh648_dpm97/mh648_dpm97/data_sheets/xmega_au_complete.pdf (Atmel, "8-bit Atmel XMEGA AU Microcontroller: XMEGA AU Manual", 8331A-AVR-07/11, chapter 32, "Program and Debug Interface" (a university's copy)). Read it from the web at that address with your tool for fetching web pages. Do not use other descriptions of the protocol. The tool shows 100,000 characters of this document at a time: chapter 32 begins in the part that starts at character 660,000 and ends in the part that starts at character 760,000.
> - Time: 90 minutes from your first command. Run `date -u` first and write the time at the top of your report; write the time again at the end.
> 
> 2. Tools (about the tools, not about the chip)
> 
> - The judge is sigrok-cli with the decoders at the commit the round names (71f4514), which is not the version the system's package has. Before any sigrok command, in every shell: `export SIGROKDECODE_DIR=/tmp/sigrok_src/lsd/decoders LD_LIBRARY_PATH=/tmp/sigrok_judge`. You may run the decoders there. You may not read the files there.
> - Python: run tests from the `sw` directory of your copy (`cd sw && python3 -m pytest -q <file>`); `mimic` is importable from there. For a test file that lives in `verif/heldout/runs2/avr_pdi/`, put `sw` and `sw/tests` on `sys.path` yourself.
> - A shell command may run for ten minutes at the most.
> - Two of the repository's own tests in `sw/tests/test_sigrok.py` fail with these newer decoders (the DMX512 decoder renamed a channel). That is known and has nothing to do with your protocol.
> - If your tool for writing files refuses `REPORT.md`, write it with a shell command; if that fails too, hand the whole report over as your last message and say so.
> 
> Your last message is the report, or says where it is, and names the verdict you claim.

## 2. After the start

At about 22:36 UTC, 31 minutes into the run, the process that runs the
sessions on the organiser's computer stopped and restarted. Four runs
were still at work and were cut off in the middle (this one, and three
others). Each was started again from its own record of what it had done,
at 22:37 UTC, with this one message, the same for all four:

> From the organising session, about the tools and not about the chip: the process that runs your session stopped at about 22:36 UTC and has been restarted. That was a fault of the tools, not of your work. Carry on from where you were. Your files in your copy are as you left them, but a command that was running may have been cut off, so check before you trust its result. The minutes lost to the stop do not count against your 90. Run `date -u` now, and note the stop and the restart in your report.

No other message went to this run, and it asked none.

The run ended at 22:44 UTC, 39 minutes after its first command, the stop
included. It says nothing was lost: its last command had finished before
the stop. Its tool for writing files refused `REPORT.md`; the run wrote it
with a shell command, as the assignment allows. All five files are the
run's own.

Afterwards the organising session ran the run's test file in the run's
own copy, changing nothing: 37 passed. `sw/tests/test_heldout_2.py` in that
copy: 7 passed (no frozen file changed).
