# FACTORY.md — Noesis Dark Factory

A four-seat coding-agent factory for the BAND × Starfield Labs Dark Factory Hackathon
(build window 14–21 December 2026, task revealed about 12 December 2026).
Team: Brillian Fikhra Andrian (solo builder, team of 1). Factory name: **Noesis Dark Factory**.

## Design in one paragraph

One human message starts the run: the job brief pasted into the BAND room. From there the
factory plans, builds, checks and accepts its own work with no human steering. The core
principle is structural separation of powers: the seat that plans never codes, the seat that
codes never declares its own work good, the seat that checks works blind from the criteria,
and the seat that accepts holds no write access to the code it judges. Every claim in the
room must carry evidence (a command run, an output seen, a file that exists).

## The band (4 seats, minimum required is 3)

| Seat | File | Owns | Never does |
|---|---|---|---|
| 1 — Lead | `mandates/01-lead.md` | Stages, slicing, handoffs, ambiguity rulings, the board | Write code, accept work |
| 2 — Builder | `mandates/02-builder.md` | Building the assigned slice to criteria | Judge its own work finished |
| 3 — Tester | `mandates/03-tester.md` | Black-box checks written blind from criteria, sealed before review | Bend a check to fit a failing build |
| 4 — Auditor | `mandates/04-auditor.md` | The sole accept/reject verdict per stage, planted-fault probes | Fix the work it judges |

Seats may share a runtime and a model (allowed by the rules). Planned model strategy:
small open-weight models served through an API for all four seats, which keeps the build
eligible for the Starfield small-model prizes and keeps cost low. If a seat stalls on a
small model, the Lead may reassign that one stage to a stronger model and records the
change and its cost in the room.

## How a stage flows

1. **Open.** The Lead restates the stage goal and writes its acceptance criteria in plain
   language on the board. A two-minute retrospective on the previous stage adds at most
   three binding rules.
2. **Seal the checks.** The Tester turns the criteria into black-box checks and commits
   them before seeing any implementation for the stage.
3. **Build.** The Builder implements the slice in small verified steps, then hands off:
   what changed, how to run it, which criteria it believes are met, exact commands and
   results.
4. **Check.** The Tester runs the full check suite (old and new) against the exact
   candidate revision and reports every result, failures with full output.
5. **Judge.** The Auditor verifies the revision identity, probes edge cases, plants at
   least one fault to confirm the checks catch it, then issues ACCEPTED or REJECTED with
   numbered findings. A narrowed criterion is recorded as NOT MET, never waived.
6. **Close or loop.** Accepted stages close on the board. Rejected work returns to the
   Lead for re-slicing. Only one stage is "in build" at a time.

## Handoff protocol

A BAND mention carries no shared memory, so every handoff message is self-contained:
goal, acceptance criteria, constraints, current state, and the evidence the receiver must
return. This costs tokens; it buys a room that a judge (or a fresh agent) can read cold
and still follow every decision.

## Hard rules (enforced by the mandates, not by goodwill)

- The finished service must build and run from a **clean container with no outbound
  network**. The Auditor tests this explicitly; failure rejects the stage.
- **No credentials in the repo, ever.** Configuration comes from environment variables.
- No check is ever edited to make a failing build pass. Criteria changes are Lead
  decisions, recorded as criteria changes.
- Mandates are **generic by design**: they name no endpoint, field, error code or anything
  from the secret task. Task detail lives only in the job brief pasted into the room.
  (The mandate test: another team building something completely different could use these
  files as they are.)

## Practice runs

Logged under `practice-runs/` as they happen. Each entry records: the practice brief,
stages passed, wall-clock time, model usage and cost, and what the factory changed about
itself afterwards. Honest failures are recorded, not deleted.

## Costs and limits (to be filled during the build window)

- Model usage per seat: —
- Total run cost: —
- Known limits of this factory: —

## What we reused

- The four mandate files in `mandates/` were written for this event and are ours.
- BAND Desktop, the BAND CLI and the coding-agent plugin are the required platform tools.
- Any open-source libraries used by the built service will be listed in the service's own
  README during the build window, with licences.
