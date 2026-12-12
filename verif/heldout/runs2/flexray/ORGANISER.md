# Messages from the organising session to this run

Everything the organising session told this run beyond the brief
(`verif/heldout/BRIEF2.md`) is on this page, word for word. The same text
went to all eight runs, with only the protocol's own lines different.

## 1. At the start (2026-12-11 22:05 UTC)

The run was started with one sentence:

> Your assignment is the file /tmp/r2_prompts/flexray.txt. Read it first, whole, and follow it. It is everything you are given.

That file, whole:

> You are one session of a held-out round. Read `verif/heldout/BRIEF2.md` in your copy of the repository first: it is your brief, and it is the same for every session of the round. What follows is everything else you are given.
> 
> 1. The assignment
> 
> - Protocol: sigrok decoder `flexray`.
> - Your copy of the repository: `/tmp/r2__flexray/mimic`. It is the round's commit 3a98e1a6, whose chip is the frozen one. Work only inside it. Other copies of the repository, and other things, are on this computer: they are out of bounds, and so are memory, past conversations, project documents and the history of this copy in git. Do not use them. Do not start other agents.
> - The specification, which is this protocol's line of `verif/heldout/specs2.tsv`: https://www.plus.ac.at/wp-content/uploads/2021/02/FlexRayCommunicationSystem.pdf (FlexRay Consortium, "FlexRay Communications System Protocol Specification", Version 2.1 Revision A, 22 December 2005, chapters 3 (coding and decoding) and 4 (frame format) (a university's copy)). Read it from the web at that address with your tool for fetching web pages. Do not use other descriptions of the protocol. The tool shows 100,000 characters of this document at a time: chapter 3 begins in the part that starts at character 100,000 and runs on into the part after it, where chapter 4 follows.
> - Time: 90 minutes from your first command. Run `date -u` first and write the time at the top of your report; write the time again at the end.
> 
> 2. Tools (about the tools, not about the chip)
> 
> - The judge is sigrok-cli with the decoders at the commit the round names (71f4514), which is not the version the system's package has. Before any sigrok command, in every shell: `export SIGROKDECODE_DIR=/tmp/sigrok_src/lsd/decoders LD_LIBRARY_PATH=/tmp/sigrok_judge`. You may run the decoders there. You may not read the files there.
> - Python: run tests from the `sw` directory of your copy (`cd sw && python3 -m pytest -q <file>`); `mimic` is importable from there. For a test file that lives in `verif/heldout/runs2/flexray/`, put `sw` and `sw/tests` on `sys.path` yourself.
> - A shell command may run for ten minutes at the most.
> - Two of the repository's own tests in `sw/tests/test_sigrok.py` fail with these newer decoders (the DMX512 decoder renamed a channel). That is known and has nothing to do with your protocol.
> - If your tool for writing files refuses `REPORT.md`, write it with a shell command; if that fails too, hand the whole report over as your last message and say so.
> 
> Your last message is the report, or says where it is, and names the verdict you claim.

## 2. After the start

No message went to this run after it started, and it asked none.

The run ended at 22:36 UTC, 31 minutes after its first command. Its tool
for writing files refused `REPORT.md`; the run wrote it with a shell
command, as the assignment allows. All four files are the run's own.

Afterwards the organising session ran the run's test file in the run's
own copy, changing nothing: 42 passed. `sw/tests/test_heldout_2.py` in
that copy: 7 passed (no frozen file changed).
