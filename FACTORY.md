# FACTORY.md — Noesis Dark Factory

A four-seat coding-agent factory built for the BAND × Starfield Labs Dark
Factory Hackathon (14–21 December 2026), Exposure track. Team: Brillian
Fikhra Andrian, solo. Another team could point these mandates at a completely
different problem: they name no endpoint, field, error code or test from this
task. Task detail lived only in the stage spec dispatched into the room.

## Design in one paragraph

Structural separation of powers. The seat that plans never codes, the seat
that codes never declares its own work good, the seat that checks works blind
from the criteria and seals its checks before seeing an implementation, and
the seat that accepts holds no write access to the code it judges. Every claim
in the room must carry evidence: a command run, an output seen, a revision
named. A narrowed criterion is recorded as NOT MET, never waived.

## The band

All four seats ran on one cloud VM (4 vCPU, 8 GiB RAM, Debian 13) with BAND
Desktop/CLI 0.6.3 and OpenCode 1.19.6 as the harness.

| Seat | Mandate | Owns | Never does |
|---|---|---|---|
| Lead | `mandates/lead.md` | Stages, slicing, handoffs, ambiguity rulings, the board, the final stage report | Write code, accept work |
| Builder | `mandates/builder.md` | Building the assigned slice to criteria, committing it | Judge its own work finished |
| Tester | `mandates/tester.md` | Black-box checks written blind from criteria, sealed before review | Bend a check to fit a failing build |
| Auditor | `mandates/auditor.md` | The sole accept/reject verdict per stage, planted-fault probes | Fix the work it judges |

Every mandate starts with the same two lines, because all seats shared one
runtime and model:

```text
Harness: OpenCode
Model: opencode/muse-ember-1.1-free
Provider: OpenCode free tier (hosted API)
```

To stand this factory up: install BAND Desktop and the CLI, sign in, install
OpenCode, create four seats, paste each mandate file as that seat's owner
instructions, put all four in one fresh room with an empty result repository,
and dispatch the job spec to the Lead with an @mention. That is the whole
setup; there is no other machinery.

## How a stage flowed

1. **Dispatch.** The human pasted the stage spec into the room once, addressed
   to the Lead. No hints, approvals or steering followed.
2. **Open.** The Lead opened board tasks for Builder, Tester and Auditor and
   restated the acceptance criteria.
3. **Seal.** The Tester wrote black-box checks from the criteria and sealed
   them before reviewing any implementation.
4. **Build.** The Builder implemented in the stage folder (copied forward from
   the previous stage) and committed, then handed off with what changed and
   how to run it.
5. **Check.** The Tester ran its sealed suite plus regressions against the
   exact candidate revision and reported every failure with output. Test bugs
   it found in its own checks were disclosed as test bugs and re-run corrected,
   never silently edited.
6. **Judge.** The Auditor verified the revision identity, probed edge cases,
   planted a fault to confirm the checks catch it, and issued ACCEPTED or
   REJECTED with numbered findings. In stage 4 it rejected the first candidate
   (`de93ca2`) over an import-floor rule; the Builder fixed it in `3a3e3f6`
   and the Auditor accepted that revision.
7. **Close.** The Lead posted the final stage report. Only then did the human
   run the shipped harness in isolated mode and dispatch the next stage.

## Results

Shipped checks, isolated mode, run by the human after each stage closed
(the full held-back suites are the judges'):

| Stage | Revision | Harness | Share | Claimed |
|---|---|---|---|---|
| 1 | `b31c7e0` | 7/8 | 87.5% | stage 1 |
| 2 | `9066e4c` | 11/12 | 89.6% | stage 2 |
| 3 | `bbacff7` | 5/6 | 87.5% | stage 3 |
| 4 | `3a3e3f6` | 5/6, with suites 1–3 re-run against the stage-4 service at 8/8, 12/12, 6/6 | 95.8% | stage 4 |

Highest contiguous stage on the final run: 3.

## What the factory caught, and what it missed

Caught, inside the room, without human help: a token-grant ambiguity in stage 1
that the Lead ruled on and the Builder fixed before acceptance; planted faults
in stages 2, 3 and 4; an import-floor violation in the first stage-4 candidate,
rejected by the Auditor and fixed by the Builder in minutes.

Missed: one date-arithmetic check per stage in stages 1–3. In each frozen
folder the service records `opened_day`/`fix_by` one day later than the spec's
simulated quarter expects. The Tester's own sealed checks did not pin that
exact day boundary, so the Auditor accepted each stage in good faith, and the
shipped harness found it afterwards. Because a stage folder is frozen once the
next spec opens, those three folders keep the failure. The stage-4 service
passes the stage 1–3 suites in full, so the band did fix the underlying
behaviour as it carried the code forward; it just could not rewrite history.
In stage 4 the remaining failure is performance: one simulated quarter's
`POST /plans` exceeded the 1-second response limit. A single-file stdlib
service that recomputes plans from scratch is simple and auditable, and that
simplicity is also its ceiling.

## Human input, stated plainly

The submitted run was not perfectly hands-off, and the room log shows it:

- Stage 1 was dispatched twice with identical content. The first dispatch
  died in its first second because the original model's free quota
  (`opencode/deepseek-v4.1-flash-free`) was exhausted before any work happened:
  no commits, no tool calls. The seats were switched to
  `opencode/muse-ember-1.1-free` and the same spec dispatched again. That
  second dispatch is the run that built everything in this repository.
- After stages 1, 2 and 3, the Auditor had accepted and every board task was
  complete, but the Lead never posted its final stage report and the room sat
  idle for hours. Each time, the human sent one short message asking the Lead
  to post the final report. No code guidance, no criteria, no steering of the
  work itself; but it was a human nudge, three times, and we count it as a
  factory defect: the Lead's mandate says to close the stage, and it did not
  do so unprompted. Stage 4 closed on its own.
- Between stages the human ran the shipped harness and dispatched the next
  spec, as the participant guide prescribes.

## Costs and time

Model spend: **US$0**. Every seat ran a free-tier hosted model; there was no
paid API, no GPU and no card anywhere in the run. `usage.json` is empty
because `harness usage` reads only Claude Code and Codex logs; per the guide,
OpenCode usage is reported here instead. From `opencode stats` on the build
machine (14–15 December, including the toy-track practice run and setup
probes, so it overstates the submitted run):

| Model | Messages | Input tokens | Output tokens | Cache read | Cost |
|---|---|---|---|---|---|
| `opencode/muse-ember-1.1-free` | 1,031 | 1.8M | 282.9K | 98.4M | $0.00 |
| `opencode/deepseek-v4.1-flash-free` | 305 | 987.9K | 147.2K | 27.6M | $0.00 |

Wall clock for the submitted run: first effective dispatch 15 December 00:02
WIB, stage 4 accepted and reported 08:28 WIB the same morning. Most of that
span was the room sitting idle waiting for Lead final reports (see above) and
the VM auto-suspending between stages. Active building per stage was minutes:
stage 1 accepted about 6 minutes after dispatch, stage 2 about 7, stage 3
about 30 including a VM suspend/resume, stage 4 about 10 including one
rejection and fix.

## Known limits

- The Lead does not reliably close a stage unprompted (three of four stages).
  A mandate line is not a scheduler; a production version of this factory
  needs a watchdog that notices "all tasks complete, no final report" and
  pokes the Lead itself.
- Free-tier quotas are a single point of failure. One model died mid-run and
  the factory only survived because a second free model was available.
- Blind checks sealed from criteria still miss exact boundary semantics the
  criteria under-specify (the one-day failures). The Tester needs a habit of
  pinning boundary days explicitly.
- The built service is one Python file per stage, stdlib only, state in a
  JSON file. Easy for judges to build and read; plan computation is
  recomputed per request and can exceed 1 second on larger quarters.

## What we reused

The four mandates were written for this event and are ours. BAND Desktop, the
BAND CLI and OpenCode are the platform tools. The built service uses only the
Python 3.12 standard library, so there are no third-party licences to list.
