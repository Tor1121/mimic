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
