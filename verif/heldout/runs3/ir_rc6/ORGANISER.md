# The organising session's messages to this run (`ir_rc6`)

Everything the organising session (Claude) did for this run that the
writer could see or that changed what the writer was given. Times are UTC,
December 14, 2026, and are approximate where they come from the owner's
messages.

## First task: stopped, the writer's machine had no way to the document (about 05:45)

The owner started the task with the text that
`python3 verif/heldout/round3.py task ir_rc6` prints. The writer's machine
allows only a list of sites, and the specification's site was not on it.
The task said so and stopped, as the brief tells it to. It wrote nothing
and pushed nothing. This happened to 22 of the 23 tasks at the same time;
the one whose document is kept on GitHub went on.

The owner then added the sites of the 23 specifications to the machine's
list and started the task again with the same text (about 06:05).

## Second task: stopped, the site refuses automated readers (about 06:08)

The task's words: "The specified PCB Heaven article returned HTTP 403.
Cloudflare verification also failed in Chrome." It wrote "Verdict: Not
done" above that. That is not this run's verdict: a task that cannot read
its document has not been given the protocol yet. Nothing written, nothing
pushed.

## The specification is replaced (06:10)

This is the case the registration provides for
([held-out-3.md](../../../../docs/held-out-3.md), "Who writes the
programs"): the organising session names another public specification.

- Was: `https://www.pcbheaven.com/userpages/The_Philips_RC6_Protocol/`,
  an article written from measurement.
- Is: `https://www.mikrocontroller.net/articles/IRMP_-_english`. The
  article of an infra-red decoding library on mikrocontroller.net, its
  appendix "IR Protocols in Detail", the table "RC6 + RC6A": carrier,
  start bit, bits, toggle bit, mode bits and the frame, as numbers.

Why this one: it is on a site the writer's machine already allows, and
the table gives the timings as text. The organising session opened it and
asked what the table holds; it did not read the article through. The
article belongs to a library that decodes this protocol. The brief
forbids reading other people's implementations, and the task's text says
again that the table is the specification and the library's source is
not. As before, the maker's own document is not public.

The third task is started with the same text as before but for the lines
that name the specification.

*Everything above this line was written and pushed (commit `6b3f21e`,
06:10) before the third task was started. What follows was added when
the round was closed.*

## Third task: delivered (commit `1b6deb0` at 06:24, pull request 100 opened at 06:24)

This task read the replaced specification and wrote the run.

## Messages after the start

None. The organising session sent this run nothing after the text below,
and answered no question. It read the run only after the pull request was
open.

## The text that started the first two tasks, whole

> Held-out round 3, protocol: ir_rc6
> Specification: https://www.pcbheaven.com/userpages/The_Philips_RC6_Protocol/
> (PCB Heaven, "The Philips RC6 IR Remote Control Protocol", August 1, 2012, an article written from measurement (the maker's document is not public; the article says which fields it could not explain))
>
> First run this, so that you have the repository as it is now:
>
> git fetch https://github.com/Tor1121/mimic.git '+refs/heads/main:refs/remotes/origin/main' && git checkout -B heldout3/ir_rc6 origin/main && git config user.name Codex && git config user.email 284363894+Tor1121@users.noreply.github.com
>
> Then read verif/heldout/BRIEF3.md and do what it says for this protocol. That file is your whole brief: nothing else will be added and no question will be answered.

## The text that started the third task, whole

> Held-out round 3, protocol: ir_rc6
> Specification: https://www.mikrocontroller.net/articles/IRMP_-_english
> (mikrocontroller.net, "IRMP - english", appendix "IR Protocols in Detail", the table "RC6 + RC6A". The table is your specification; the article belongs to a decoding library, and that library's source code is not to be read. This replaces the article named in the repository's list, which its site would not show.)
>
> First run this, so that you have the repository as it is now:
>
> git fetch https://github.com/Tor1121/mimic.git '+refs/heads/main:refs/remotes/origin/main' && git checkout -B heldout3/ir_rc6 origin/main && git config user.name Codex && git config user.email 284363894+Tor1121@users.noreply.github.com
>
> Then read verif/heldout/BRIEF3.md and do what it says for this protocol. That file is your whole brief: nothing else will be added and no question will be answered.
