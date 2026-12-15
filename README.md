# Noesis Dark Factory — Exposure

Entry for the BAND × Starfield Labs Dark Factory Hackathon (build window
14–21 December 2026), Exposure track.

**Team:** Brillian Fikhra Andrian (solo, team of 1). The factory is four
coding-agent seats in one BAND room — Lead, Builder, Tester, Auditor — all
running OpenCode with the free model `opencode/muse-ember-1.1-free`. One human
dispatched each stage's spec (stage 1 twice with identical content, after the
first dispatch died instantly on an exhausted free-model quota; see
`FACTORY.md`), and the seats planned, built, checked and accepted the code
themselves. `FACTORY.md` explains how the factory works, what it cost, and
where it fell short, including three human nudges asking the Lead to post its
final report after stages 1–3.

## How to read this repository

| Path | What it is |
|---|---|
| `FACTORY.md` | The factory: seats, design choices, costs, failure handling |
| `mandates/` | One generic mandate per seat (`lead.md`, `builder.md`, `tester.md`, `auditor.md`), each naming its harness and model |
| `room.json` | The full BAND room session, downloaded unchanged from the Band console |
| `usage.json` | Output of `python -m harness usage`. It reads only Claude Code and Codex logs, so it is empty for our OpenCode seats; model, token and spend figures are reported in `FACTORY.md` instead, as the participant guide instructs |
| `stage-1/` … `stage-4/` | One complete, buildable Exposure service per stage. Each folder is the previous stage carried forward and widened: a single-file Python 3.12 stdlib service (`app.py`), its `Dockerfile`, and `RUN.md` |

Start with `stage-4/RUN.md` to run the final service, or any earlier folder to
see that stage exactly as the band left it. Earlier folders were frozen once
the next stage's spec was dispatched and were never edited afterwards.

## What Exposure does

Exposure tracks which software an organisation's deployments run, which
security advisories expose them, and what to patch each day within the
maintenance slots available. The judges' harness plays the world (releases,
advisories, scans) and asks the service for a daily patch plan over HTTP, with
a 1-second response limit, in an isolated container with no outbound network.

- **Stage 1** — deployments, releases, advisories, scans, exposures with
  fix-by days, daily patch plan.
- **Stage 2** — packages from four ecosystems with their own versioning,
  upgrades that share a slot, a browser dashboard.
- **Stage 3** — releases that depend on other packages, exposures as they
  stood on an earlier day.
- **Stage 4** — amended and withdrawn advisories, late scans, accepted risk,
  upgrades that fail.

## Shipped-check results (isolated mode, our own runs)

Each stage folder was checked with
`python -m harness run --track exposure --stage N --mode isolated` right after
the band closed that stage:

| Stage | Revision | Auditor verdict in room | Harness (that stage's suite) | Share | Claimed |
|---|---|---|---|---|---|
| 1 | `b31c7e0` | ACCEPTED, 18/18 probes | 7/8 | 87.5% | stage 1 |
| 2 | `9066e4c` | ACCEPTED, planted fault caught | 11/12 | 89.6% | stage 2 |
| 3 | `bbacff7` | ACCEPTED, 7/7 criteria met | 5/6 | 87.5% | stage 3 |
| 4 | `3a3e3f6` | ACCEPTED, 8/8 criteria met | 5/6 | 95.8% | stage 4 |

The stage-4 run also re-ran the earlier suites against the stage-4 service:
stage 1 8/8, stage 2 12/12, stage 3 6/6, highest contiguous stage 3.

Honest failures, left exactly as they are: one date check in each of stages
1–3 fails by a day in that stage's own folder (`opened_day`/`fix_by` recorded
one day late), and those folders stay frozen. In stage 4, one simulated
quarter fails because a `POST /plans` answer took longer than the 1-second
limit. We report these rather than hide them; `FACTORY.md` discusses what the
factory caught, what it missed, and why.
