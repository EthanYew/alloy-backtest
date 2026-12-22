# Runbook: from install to graded results

You talk to your coding agent; it runs the scripts and stops whenever a decision is yours. Two people are involved:

- **The agent:** Claude Code (or another agent) with the backtest skill, signed in to your tools.
- **The engineer:** someone who worked the incidents. They make every decision the agent drafts.

The examples below follow a made-up team whose arm stacks cups, the same team as in the [demo](examples/demo/README.md). Dev is their engineer.

## The flow

Steps 0 to 3 happen once. Steps 4 to 12 repeat for each case. Orange steps stop for the engineer, green steps run on their own, and step 10 happens in a separate session that has never seen the keys.

```mermaid
flowchart TB
  subgraph once["Once per team: about 1–1.5 hours of the engineer's time"]
    direction LR
    s0["0 Install"] --> s1["1 Survey and scope"] --> s2["2 Collect"] --> s3["3 Find candidates"]
  end
  subgraph each["Each case: about 45–65 minutes, plus 10–20 minutes waiting on Alloy"]
    direction LR
    s4["4 Write the case<br/>and key"] --> s5["5 Freeze at the<br/>decision time"] --> s6["6 Leak review"] --> s7["7 Package"] --> s8["8 Bundle"] --> s9["9 Approve"] --> s10["10 Ask Alloy"] --> s11["11 Grade"] --> s12["12 Rule"]
  end
  s3 -->|"pick cases"| s4
  s12 --> out["report.html<br/>fde-brief.md"]
  s9 -.->|"verify: any change since<br/>approval stops the ask"| s10
  classDef eng fill:#fde7c8,stroke:#c77700,color:#000
  classDef auto fill:#d8f0dc,stroke:#2e7d32,color:#000
  classDef sep fill:#dde6f6,stroke:#3355aa,color:#000
  class s0,s1,s3,s4,s5,s6,s8,s9,s12 eng
  class s2,s7,s11 auto
  class s10 sep
```

## At a glance

| # | Step | The engineer | Engineer's time | Agent's time | Output |
| --- | --- | --- | --- | --- | --- |
| 0 | Install | Installs, signs in, runs the demo | 10–20 min | 1 min | plugin installed |
| 1 | Survey and scope | Corrects the source map, approves the scope | 10–20 min | 5–10 min | `sources.md`, `scope.md` |
| 2 | Collect | Answers questions | 5 min | seconds for git; 15–60 min for other tools | `records.jsonl` |
| 3 | Find candidates | Picks one case to start | 15–20 min | 20–30 min | `shortlist.md` |
| 4 | Write the case | Sets the decision time, corrects and approves the key | 15–25 min | 5 min | `cases/<ID>/` |
| 5 | Freeze | Says whether any held record was known in time | 5 min | seconds | `admissions.json` |
| 6 | Leak review | Confirms or changes each drafted decision | 2–5 min | seconds | `leaks.json` |
| 7 | Package | | | seconds | `ask/`, `review.md` |
| 8 | Bundle | Exports non-MCAP recordings, decides any flag | 5–10 min | seconds | `bundle/` |
| 9 | Approve | Reads the review page, approves by name | 5 min | seconds | `manifest.json` |
| 10 | Ask Alloy | Asks once in a separate session, saves the reply | 7–12 min, plus 10–20 min waiting | | `reply.md`, `receipt.json` |
| 11 | Grade | | | 2–5 min | `grades/` |
| 12 | Rule | Rules on the case, with a reason and next step | 5 min, plus 15 min once | seconds | `report.html` |
| | **One case, end to end** | | **1.5–2.5 hours**, plus 10–20 min waiting | **1–2 hours** | |
| | **Each further case** | | **45–65 min**, plus 10–20 min waiting | about 10 min | |

Most of the first case's time goes on setup done once. Five cases come to 4.5–7 hours of the engineer's time over 1.5–2 days. The readiness report alone takes about an hour. Only collection (3 seconds for git) and readiness (under a second) have been timed, on a repo of about 1,000 records; the rest are estimates.

At any point, ask the agent where things stand:

> **You:** Where are we?
>
> **Agent:** ARM-7 is approved and ready to ask. Next: in a separate session, run `verify`, ask Alloy, and save the reply to `cases/ARM-7/reply.md`.

## 0. Install

- Claude Code and Python 3.11+. In Claude Code: `/plugin marketplace add EthanYew/alloy-backtest`, then `/plugin install alloy-backtest`. Or clone the repo and point the agent at `skills/backtest/SKILL.md`.
- For the sources you use: `gh` signed in, and the Atlassian and Slack MCP servers.
- Graders: the `claude` and `codex` CLIs signed in, or others set in `graders/graders.toml`. **Each grader's provider sees your answer keys.**
- A working folder outside your code repo, such as `~/backtest-runs/stacker/`. It holds your history and keys: never commit it to a public repo.
- Run the [demo](examples/demo/README.md) once. It needs no accounts.

> **You:** Check my setup for a backtest.
>
> **Agent:** Python, git and `gh` are fine. Atlassian is signed in; Slack isn't. Run `/mcp` to sign in to Slack if your incidents are discussed there. The `mcap` CLI is missing, which matters only if your recordings are compressed.

## 1. Survey and scope

The agent maps where your incidents live before collecting anything, then drafts what it will read. Nothing is read until you approve.

> **You:** Run a backtest on our history. Start by mapping the sources and proposing a scope for me to approve.
>
> **Agent:** Here's what I found:
> - **Bugs:** Jira project ARM (issue type Bug) and the #stacker channel.
> - **Write-ups:** Confluence postmortems in the space ENG.
> - **Fixes:** commits name the ticket ("ARM-7: ...").
> - **Recordings:** MCAP files in `/data/sessions`, with `commit` in each sidecar.
>
> Proposed scope: those four sources from 1 January to 31 March, at UTC−7. Who sees what: I see all of it, the graders see the keys, and Alloy sees only what you approve. Is that right?
>
> **You:** Also read #field-issues. We mark field bugs with the label `field`.
>
> **Agent:** Added. I've saved the label in `profile.json`, so readiness counts those tickets as incidents. The map is saved to `sources.md`, so next time I'll ask only what changed.

## 2. Collect

The agent collects everything in scope. Git and GitHub take one script, which only reads your repo. The agent reads Jira, Confluence and Slack through your MCP servers, then checks the result and tells you what it couldn't collect.

> **Agent:** I collected 1,240 records and 380 recordings. Two notes: Slack's export has dates but no times for 40 messages, and 3 Jira tickets were imported, so their created times are the import date. I've used the dates written in those tickets instead.

Recordings that aren't MCAP are fine for now: the agent lists them from your session logs, and only the cases you choose need exporting.

## 3. Find candidates

The readiness script looks for incidents with a first report, a written cause and a traceable fix. The agent then reads every candidate itself, because the patterns pass progress reviews and miss short notes about real faults.

> **Agent:** Readiness: 14 candidates, 7 eligible. I've drafted a shortlist: 3 rows are progress reviews, so I'd drop them, and one row joins two incidents from the same day, so I'd split it. I suggest starting with ARM-7, cups dropping off tall stacks: it has two recordings, a postmortem and a fix commit.
>
> **You:** Start with ARM-7. Add ARM-12 later; nobody wrote it up, but I remember it.

Start with one case end to end, then add more, up to about five. Prefer incidents that were hard to solve, and include one where "can't tell yet" was the honest answer at the time. With fewer than five eligible, the verdict is "ready for a one-case pilot": a pilot of the flow, not a verdict on Alloy.

## 4. Write the case and key

The agent drafts the case from the history, then interviews you. The **decision time** is the moment you'd have wanted an answer, before anyone knew the cause. The **key** says what the right answer was and what the evidence at the time could support.

> **Agent:** I've drafted ARM-7. The suggested decision time is 13:20, the end of the first recording after the report. Question 4: when did anyone first suspect the suction cup? The history shows a Slack message at 14:02.
>
> **You:** We asked at 15:30, after the second run started. The worn cup was a guess then; nobody had checked it.
>
> **Agent:** I've set the decision time to 15:30, with that as its basis. Draft key: the cause is a worn suction cup sealing late; the next step is to swap the cup and rerun a tall stack. Expected sources: ARM-3 and the Stacker overview page. Those are word-matching guesses, so check them, then save `key.draft.md` as `key.md`.

Nothing runs on a draft: the next step refuses a case without a decision time or a `key.md`. The key never goes to Alloy.

## 5. Freeze at the decision time

The cutoff admits what existed at the decision time, uses each page as it stood then, and excludes everything later. A record dated only to the decision day is **held**, because its order on the day is unknown.

> **Agent:** 6 records admitted, 3 excluded, 1 superseded and 2 held. The held ones are the ARM-7 ticket and "Swapped the cup, testing now", both dated 9 March with no time. Were either known before 15:30?
>
> **You:** The ticket was filed that morning. The swap came after we asked.
>
> **Agent:** I've timed the ticket to the morning, with "Dev recalls it was filed that morning" as the basis, and left the swap held. The 15:10 recording runs past 15:30, so it will be trimmed.

## 6. Leak review

The scan flags admitted records that contain the key's answer, and drafts a decision for each: `keep` for knowledge the team really had at the time, `exclude` when it gives the answer away.

> **Agent:** One flag: the 14:02 Slack message says "could be a worn suction cup again?". Draft: keep, because it was written before 15:30 and the team had that idea then. Exclude it only to test whether Alloy finds the cause without the hint.
>
> **You:** Keep it. Confirm the drafts as Dev.

Every flag records who confirmed it. Packaging refuses to run while any flag is undecided.

## 7. Package

The agent builds `ask/`, the question and approved evidence for Alloy, only from admitted records. The build refuses to finish if it finds text from the key, in the evidence or in the question. It also writes `review.md`, a one-page summary kept beside `ask/`, never in it.

## 8. Bundle

The bundle prepares the upload. It trims recordings to the decision time, drops topics you name, scans recording metadata for key text, and checks that every recording the case names is there. Your source files are never changed.

> **Agent:** The bundle is ready for approval. I trimmed the 15:10 recording at 15:30 and dropped the camera topic from both recordings, as agreed. `documents.zip` holds the question and 7 records.

A missing recording blocks the bundle. If the case holds without it, you waive it with a reason. Exporting non-MCAP recordings and blurring faces in images you keep are still manual.

## 9. Approve

You read `review.md` and approve by name. Approval hashes everything that would be sent, including the source recordings; any later change fails `verify`.

> **Agent:** `review.md` is ready: the question, 7 records in, 1 held, 3 excluded with reasons, the leak decision, two recordings (one trimmed) and commit abc1234. Read it, and tell me when to approve.
>
> **You:** Read it. Approve ARM-7 as Dev.

The agent approves only when you say so, in your name.

## 10. Ask Alloy (a separate session)

The agent that wrote the key must not ask, so use Alloy's own interface or a fresh session that sees only `bundle/`.

1. Run `python3 -m backtest verify cases/ARM-7`.
2. Pin a private repo or branch at the commit in `bundle/code.txt`. If Alloy can see your live repo, it can see the fix.
3. Upload `bundle/sdk-upload/` and attach `bundle/documents.zip`.
4. Paste the question from `question.md` and ask it once.
5. Save the whole reply to `cases/ARM-7/reply.md`, and fill in `receipt.json` from `receipt.template.json`.

Until the receipt is complete, the report calls the handoff unverified, because the receipt is the only record of what Alloy was given.

## 11–12. Grade and rule

Two graders score the reply against the key using the [rubric](skills/backtest/reference/rubric.md), each with reasons and an outcome. Graders read the approved evidence text but not the recordings, so a claim that rests on a recording is marked unverified. The agent drafts a ruling from the criteria the graders agree on. You fill in the rest and confirm it.

> **Agent:** Both graders scored ARM-7. They agree on cause (2 of 2) and fix (1 of 2), and both call it useful. They disagree on evidence: one gave 2, the other gave 1 because the reply rests on the 13:00 recording, which graders can't see. What's your score for evidence, your reason, and the next step you'd accept?
>
> **You:** Evidence 1. Useful: it named the late seal and said to check the cup first. I'd accept: swap the cup and rerun a tall stack.
>
> **Agent:** Ruled as Dev. The report and the brief are rebuilt. The headline now reads: Alloy produced an engineer-accepted next step in 1 of 1 completed cases.

`cases/report.html` shows the scores side by side, what was held back, and four citation checks: whether each cited source exists, was in the frozen history and supports the claim, and whether the reply found the team's older knowledge. `cases/fde-brief.md` is a one-page summary you can share with Alloy if you choose. A case Alloy never answered is marked `blocked`, never scored as zero.

## Commands the agent runs

| Step | Command |
| --- | --- |
| 0 | `python3 -m backtest doctor` |
| 2 | `python3 -m backtest collect-git REPO --out git.jsonl --offset=+02:00 [--prs] [--issues] [--docs GLOB] [--notes DIR] [--sections DOC] [--since DATE] [--until DATE]` |
| 2 | `python3 -m backtest index RECORDINGS_DIR --offset=+02:00 --out recordings.jsonl` |
| 2 | `python3 -m backtest check records.jsonl --recordings recordings.jsonl` |
| 3 | `python3 -m backtest readiness records.jsonl --recordings recordings.jsonl --out readiness/ --profile profile.json` |
| 4 | `python3 -m backtest draft-case N --readiness readiness/readiness.json --records records.jsonl --recordings recordings.jsonl --out cases/<ID> --profile profile.json` |
| 5 | `python3 -m backtest cutoff cases/<ID> --records records.jsonl --recordings recordings.jsonl` |
| 6 | `python3 -m backtest leaks cases/<ID> --records records.jsonl [--accept-drafts --by NAME]` |
| 7 | `python3 -m backtest package cases/<ID> --records records.jsonl` |
| 8 | `python3 -m backtest bundle cases/<ID> --recordings recordings.jsonl [--drop-topics 'camera\|image']` |
| 9 | `python3 -m backtest approve cases/<ID> --by NAME`, then `verify cases/<ID>` |
| 11 | `python3 -m backtest grade cases/<ID> --graders graders/graders.toml --rubric skills/backtest/reference/rubric.md` |
| 12 | `python3 -m backtest report cases --records records.jsonl`, then `rule cases/<ID> --by NAME [--reason R --action A]` |
| any | `python3 -m backtest status cases` |

Files and fields are in the [case schema](skills/backtest/reference/case-schema.md). How to collect from each tool is in [collecting](skills/backtest/reference/collecting.md).

## Still manual

- **Asking Alloy** (7–12 minutes a case) needs Alloy's own interfaces to automate.
- **Exporting** non-MCAP recordings, and **blurring** faces in images you keep.

Two steps stay manual on purpose: the engineer approves every key, and Alloy is asked from a session that has never seen the keys.

## Never

| Don't | Because |
| --- | --- |
| Paste a key, a grade or `leaks.json` into Alloy | They hold the answers |
| Ask Alloy from the session that wrote the keys | That session knows the answers |
| Commit the working folder to a public repo | It holds your history and your keys |
| Let the agent approve, rule or decide a flag without your say-so | Those decisions are yours |
