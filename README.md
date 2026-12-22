# Alloy Backtest (prototype)

Turn a robotics team's closed incidents into frozen test cases for Alloy, the robotics debugging agent: each case is rebuilt as it stood before the fix, asked once, and graded against an answer key the team wrote. The team controls every step and can audit every file.

This prototype covers the customer's side: finding candidate incidents, checking whether the history is ready, cutting each case off at the moment of the decision, reviewing leaks, packaging an approved payload, laying it out the way Alloy takes uploads, and grading replies. **It does not upload to Alloy or ask it anything.** Asking is a person's step, in a session that never sees the keys.

## Try it in two minutes, no accounts needed

A made-up team with a cup-stacking arm, two recordings and one incident:

```sh
python3 examples/demo/make_demo.py demo-run
D=demo-run; C=$D/cases/ARM-7
python3 -m backtest index $D/recordings --offset=-07:00 --out $D/recordings.jsonl
python3 -m backtest check $D/records.jsonl --recordings $D/recordings.jsonl
python3 -m backtest readiness $D/records.jsonl --recordings $D/recordings.jsonl --out $D/readiness
python3 -m backtest cutoff $C --records $D/records.jsonl --recordings $D/recordings.jsonl
python3 -m backtest leaks $C --records $D/records.jsonl
# Read each flag's drafted decision in $C/leaks.json, change any you disagree with, then confirm the rest:
python3 -m backtest leaks $C --records $D/records.jsonl --accept-drafts --by "your name"
python3 -m backtest package $C --records $D/records.jsonl
python3 -m backtest approve $C --by "your name"
python3 -m backtest bundle $C --recordings $D/recordings.jsonl --drop-topics camera
python3 -m backtest grade $C --graders tests/fixtures/graders.toml --rubric skills/backtest/reference/rubric.md
python3 -m backtest report $D/cases --records $D/records.jsonl
# Fill any empty criteria in $C/rulings.draft.json, then:
python3 -m backtest rule $C --by "your name"
```

Then open `demo-run/cases/report.html`. The demo's grader is a stub that calls no model. Tests: `python3 -m unittest discover tests`.

What to look for: the incident's own ticket is **held** (only its date is known, so its order on the day is unknown); the Slack post with a timestamp is admitted; the page is rolled back to the version current at the time; the postmortem and the fix are excluded; the older ticket on the same fault stays in; and the recording that runs past the decision is trimmed to it in the bundle, with the camera topic dropped from both. `review.md` in the case folder is the one page to read before approving.

## Use it on your own team

Follow `RUNBOOK.md`: it says, step by step, what the agent does and what the engineer decides, from install to graded results, with time estimates for each step. For five cases, expect about 5–8.5 hours of an engineer's time over 1.5–2 days, or about an hour for the readiness verdict alone. Start with `python3 -m backtest doctor`.

Install it as a Claude Code plugin (`/plugin marketplace add EthanYew/alloy-backtest`, then `/plugin install alloy-backtest`), or point your agent at `skills/backtest/SKILL.md`. Your agent reads Jira, Confluence, Slack and GitHub through the MCP servers or CLIs you already use, writes `records.jsonl`, and runs the steps. It stops for a person at scope, case choice, keys, leak decisions, approval and rulings.

If your history is thin, the readiness report is the result: it says which incidents are eligible and what to start capturing.

Requires Python 3.11+, standard library only.

## What's real and what's manual

| Step | Status |
| --- | --- |
| Mapping where the team's incidents live | Your agent, with the engineer: `sources.md` and a `profile.json` of the team's own labels and words. No layout is assumed |
| Collecting from git and GitHub | Scripted: `backtest collect-git` (commits, every version of named docs, PRs, issues with comments, notes outside git, sections of a fix log) |
| Collecting from Jira, Confluence, Slack | Your agent, through your own MCP servers, following `reference/collecting.md`. Not scripted |
| Recordings | MCAP files with a `*metadata*.json` sidecar; start and end are read from the file, the code revision from the sidecar |
| Discovery and readiness | Scripted: general patterns plus the team's profile, and fix links from commits and PRs that name a ticket. Then the agent reads every candidate and drafts a shortlist; a person picks the cases |
| Drafting each case | Scripted: `draft-case` pre-fills the case, the interview and a draft key from the history. An engineer corrects them; nothing runs on a draft |
| Cutoff, leak flags, package, approval, bundle check | Scripted. Each leak flag comes with a drafted decision, and each payload with a one-page `review.md`; a person confirms the flags and approves the payload |
| Trimming recordings and dropping topics | Scripted in `bundle`: cut to the decision time, chosen topics (such as camera images) dropped, source files untouched. Compressed MCAP needs the `mcap` CLI. Exporting to MCAP and blurring kept images are manual |
| Uploading and asking Alloy | Manual, by a person, outside this tool |
| Grading | Commands in `graders/graders.toml`; the example runs Claude Code and Codex CLI, each under your own account |
| Rulings | Drafted where graders agree; an engineer fills the disputed criteria and confirms with `rule`. No headline until someone rules |

Not collected: ClickHouse rows, Grafana dashboards.

## Who sees what

Your agent sees the history in scope and the keys. **Each grader's provider sees the keys**, so choose graders you already trust with this data. Alloy sees only the approved payload a person gives it. See `skills/backtest/reference/trust-and-privacy.md`.

"Customer-controlled" is not "neutral": graders are models with blind spots. That is why two graders from different providers score each case, disagreements are shown, and an engineer rules.

## Layout

```
skills/backtest/SKILL.md       the steps, the stops for a person, the three contexts
skills/backtest/reference/     rubric, file schema, collecting, interview, trust and privacy
backtest/                      the scripts (python3 -m backtest <step>)
graders/                       grader config and an LLM grader for claude or codex
examples/demo/                 the made-up team
tests/                         unit tests on the demo
```

## License

MIT. See `LICENSE`.
