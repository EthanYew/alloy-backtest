# Synthetic demo: a cup-stacking incident

**This is a workflow demonstration. No request is sent to Alloy and no model grades an answer.** A script makes up a small team's history, the answer key and a prewritten reply from Alloy. Two fixture graders return fixed scores.

## What this demo is for

The demo walks one made-up incident through every Backtest step in a few minutes, with no accounts, so you can see what each step does and what it produces before using your own history.

Each command below is one step of the [runbook](../../RUNBOOK.md). Every step reads plain files and writes plain files that you can open. Each section says:

- **Why:** what problem the step solves.
- **What to look at:** the file it writes, and what to notice in it.
- **With your own history:** what changes on a real run.
- **Say to the agent:** on a real run you don't type these commands; you talk to the agent, which runs them and stops for your decisions. This line shows what you might say.

## The made-up incident

A team's arm stacks cups. One morning it starts dropping about one cup in five at the top of tall stacks. At 15:30 the engineer asks:

> The arm has been dropping about one cup in five at the top of tall stacks since this morning. The 13:00 recording is attached. Why is it dropping cups, and what should we check first?

That moment, 15:30 on 9 March, is the **decision time**. The cause turned out to be a worn suction cup, but nobody had confirmed that yet. A fair test gives Alloy only what existed at 15:30. Here is how each piece of the team's history is treated:

```mermaid
flowchart LR
  subgraph earlier["Before 9 March"]
    direction TB
    a1["ARM-3, February:<br/>vacuum sensor reads late<br/><b>kept</b>: older knowledge"]
    a2["Stacker overview page,<br/>2 March version<br/><b>used</b>: current at 15:30"]
    a3["Commit abc1234:<br/>log vacuum_late<br/><b>kept</b>"]
  end
  subgraph day["9 March, before 15:30"]
    direction TB
    b1["13:00 recording<br/><b>kept</b>"]
    b2["14:02 Slack: a worn<br/>suction cup again?<br/><b>flagged, then kept</b>"]
    b3["15:10 recording<br/><b>trimmed at 15:30</b>"]
  end
  T(("15:30<br/>decision"))
  subgraph later["After the decision"]
    direction TB
    d1["ARM-7 fix comment,<br/>10 March<br/><b>excluded</b>"]
    d2["Postmortem, 12 March<br/><b>excluded</b>"]
    d3["Overview page,<br/>20 March version<br/><b>excluded</b>"]
  end
  subgraph unknown["9 March, time of day unknown"]
    direction TB
    c1["ARM-7 ticket<br/><b>held</b>"]
    c2["Slack: swapped the cup<br/><b>held</b>"]
  end
  earlier --> day --> T --> later
  unknown -.->|"before or after?<br/>a person decides"| T
```

| Evidence | Treatment | Why |
| --- | --- | --- |
| An older ticket describing a similar fault (ARM-3) | Included | It is knowledge the team really had |
| A page edited after the incident | The version current at 15:30 is used | Later edits may contain the answer |
| Timestamped discussion before 15:30 | Included | It existed at the decision time |
| The 14:02 message suggesting a worn cup | Flagged as a possible leak, then kept | It names the answer, but it was known at the time |
| The incident ticket and a message that have only a date | Held for review | Their position within the day is unknown |
| Later fix comments and the postmortem | Excluded | They were written after the decision |
| A recording running past 15:30 | Trimmed at 15:30 | The part after the decision time didn't exist yet |

The supplied reply suggests a worn suction cup or a vacuum leak, and a cup swap followed by another tall-stack run. It is illustrative text written into the fixture, not evidence of Alloy's performance.

## How the steps fit together

```mermaid
flowchart LR
  gen["make_demo.py"] --> hist["records.jsonl<br/>recordings/"]
  hist --> idx["index · check<br/>· readiness"] --> cand["candidates.md"]
  gen --> casef["cases/ARM-7/<br/>case.json, question.md,<br/>key.md, reply.md"]
  casef --> cut["cutoff"] --> adm["admissions.json"]
  adm --> lk["leaks"] --> lj["leaks.json"]
  lj --> pk["package"] --> ask["ask/ · review.md"]
  ask --> bd["bundle"] --> bun["bundle/"]
  bun --> ap["approve · verify"] --> man["manifest.json"]
  man --> gr["grade"] --> grd["grades/"]
  grd --> rp["report · rule"] --> out["report.html<br/>fde-brief.md"]
  classDef cmd fill:#d8f0dc,stroke:#2e7d32,color:#000
  class gen,idx,cut,lk,pk,bd,ap,gr,rp cmd
```

Green boxes are commands; the others are the files they write. On a real run, two steps that the demo skips sit between them: `draft-case` drafts the case files from the history, and a person asks Alloy between `verify` and `grade`.

## Run it

If you have not cloned the repository yet, follow the [setup commands](../../README.md#use-your-own-history) first.

Use Python 3.11+ and run every command **from the repository root**. No package installation or accounts are needed. The first two lines set where the demo writes its files: a new folder beside the checkout, so nothing lands inside the repository. Run them in the same terminal as the rest.

### 1. Make the history and find the incident

**Why:** Backtest works on a team's collected history: tickets, chat, pages and commits in `records.jsonl`, and recordings listed in `recordings.jsonl`. It then looks for incidents that can be tested, meaning ones with a first report, a written cause and a traceable fix.

```sh
# Where the demo writes its files, and the case it will build
BACKTEST_DEMO_RUN=../alloy-backtest-demo
BACKTEST_DEMO_CASE="$BACKTEST_DEMO_RUN/cases/ARM-7"
# Make up the team's history, two recordings and the ARM-7 case
python3 examples/demo/make_demo.py "$BACKTEST_DEMO_RUN"
# List each recording's start, end and code revision; the made-up team is at UTC-7
python3 -m backtest index "$BACKTEST_DEMO_RUN/recordings" --offset=-07:00 --out "$BACKTEST_DEMO_RUN/recordings.jsonl"
# Check the records are well formed, and note anything not collected
python3 -m backtest check "$BACKTEST_DEMO_RUN/records.jsonl" --recordings "$BACKTEST_DEMO_RUN/recordings.jsonl"
# Find incidents that can be tested, and what evidence each one lacks
python3 -m backtest readiness "$BACKTEST_DEMO_RUN/records.jsonl" --recordings "$BACKTEST_DEMO_RUN/recordings.jsonl" --out "$BACKTEST_DEMO_RUN/readiness"
```

**What to look at:** `readiness/candidates.md` in the output folder. It lists one eligible incident, ARM-7, so the verdict is "ready for a one-case pilot".

**With your own history:** your agent collects the history from git, GitHub, Jira, Confluence and Slack (runbook steps 1–3). Then `draft-case` drafts the case's `case.json`, `question.md` and key from the history, and the engineer corrects them (step 4). The demo script writes those files ready-made.

**Say to the agent:** "Run a backtest on our history. Start by mapping the sources and proposing a scope for me to approve." Later: "Start with ARM-7. Draft the case and walk me through the interview."

### 2. Freeze the history at the decision time

**Why:** Alloy should see only what existed at 15:30. The cutoff gives every record a status: admitted, excluded, superseded (an older version of a page) or held (date-only, on the decision day). It also marks recordings that run past the decision time for trimming.

```sh
# Decide what existed at the decision time
python3 -m backtest cutoff "$BACKTEST_DEMO_CASE" --records "$BACKTEST_DEMO_RUN/records.jsonl" --recordings "$BACKTEST_DEMO_RUN/recordings.jsonl"
```

**What to look at:** `admissions.json` in the case folder. The two date-only records are `held`, the fix comment and postmortem are `excluded`, and the 15:10 recording is marked `trim`.

**With your own history:** the engineer reads the held list. If they know a held record came before the decision, its time is corrected and the cutoff runs again (step 5).

**Say to the agent:** "Show me the held records for ARM-7." Then answer its question, for example: "The ticket was filed that morning. The swap came after we asked."

### 3. Review possible leaks

**Why:** a record can exist before the decision time and still give the answer away. The leak scan flags admitted records that contain the key's answer phrases, and drafts a decision for each one: `keep` for knowledge the team really had, or `exclude`. A person confirms every decision.

```sh
# Flag admitted records that contain the answer, each with a drafted decision
python3 -m backtest leaks "$BACKTEST_DEMO_CASE" --records "$BACKTEST_DEMO_RUN/records.jsonl"
```

**What to look at:** `leaks.json` in the case folder. The 14:02 message mentions a worn cup, which matches the key, but it was written before the decision. Its drafted decision is `keep`.

Confirm the drafts:

```sh
# Confirm every drafted decision, recording who confirmed it
python3 -m backtest leaks "$BACKTEST_DEMO_CASE" --records "$BACKTEST_DEMO_RUN/records.jsonl" --accept-drafts --by "demo reviewer"
```

**With your own history:** the engineer reads each draft and changes any they disagree with before confirming (step 6).

**Say to the agent:** "Show me the leak flags with your drafted decisions." Then: "Keep it. Confirm the drafts as Dev."

### 4. Build what Alloy would be given

**Why:** the payload for Alloy is built only from admitted records, and the build refuses to finish if it finds text from the key. A one-page review sits beside the payload, never inside it, so the engineer can check what goes out.

```sh
# Build the payload for Alloy and the review page
python3 -m backtest package "$BACKTEST_DEMO_CASE" --records "$BACKTEST_DEMO_RUN/records.jsonl"
```

**What to look at:** `ask/` holds the question and the evidence. `review.md` lists what goes in, what was held or excluded and why, the leak decisions, the recordings and the code revision.

**Say to the agent:** nothing; the agent packages the case on its own once the leak flags are decided.

### 5. Make the upload bundle

**Why:** Alloy's storage accepts only `.mcap`, `.json` and `.yaml` files, and one bad file fails the whole upload. The bundle trims recordings to the decision time, drops topics the team doesn't want to share, and checks that every recording the case names is there. It never changes the source files.

```sh
# Trim recordings at 15:30, drop the camera topic, zip the documents, check the result
python3 -m backtest bundle "$BACKTEST_DEMO_CASE" --recordings "$BACKTEST_DEMO_RUN/recordings.jsonl" --drop-topics camera
```

**What to look at:** in `bundle/`, the files `check.json` (is the bundle ready for approval?), `documents.zip` (the text for a chat attachment) and `sdk-upload/` (the trimmed recordings). The camera topic is dropped from both recordings, and `review.md` now ends with an upload inventory.

**With your own history:** choose the topics to drop from what the question needs and what the team agrees to share. Recordings in other formats are exported to MCAP first (step 8).

**Say to the agent:** "Build the bundle for ARM-7 and leave out the camera topics."

### 6. Approve and lock the case

**Why:** approval records exactly what would be sent: the case files, the payload, the bundle, and the source recordings it was built from, each with a hash. If anything changes afterwards, `verify` fails, so nobody can ask Alloy with a case that differs from the approved one.

```sh
# Approve by name; this hashes everything that would be sent
python3 -m backtest approve "$BACKTEST_DEMO_CASE" --by "demo reviewer"
# Confirm nothing has changed since approval (run this before asking Alloy)
python3 -m backtest verify "$BACKTEST_DEMO_CASE"
```

**What to look at:** `manifest.json` in the case folder: the hashes, who approved and when.

**Say to the agent:** "I've read the review page. Approve ARM-7 as Dev." The agent approves only when you say so, in your name.

### Skipped in the demo: asking Alloy

On a real run, a person in a separate session that has never seen the key uploads the bundle, asks the question once and saves the whole reply to `reply.md`. They then fill in `receipt.json` from `receipt.template.json`, recording what Alloy was actually given (step 10). The demo already has a `reply.md` and no receipt, so its report calls the handoff unverified.

### 7. Grade the reply

**Why:** two independent graders score the reply against the key, using the rubric, and give a reason for each score and an outcome. Where they disagree is shown, not averaged away.

```sh
# Score the reply with two graders (fixed test graders in the demo)
python3 -m backtest grade "$BACKTEST_DEMO_CASE" --graders tests/fixtures/graders.toml --rubric skills/backtest/reference/rubric.md
# Build the report, and draft a ruling from the grades
python3 -m backtest report "$BACKTEST_DEMO_RUN/cases" --records "$BACKTEST_DEMO_RUN/records.jsonl"
```

**What to look at:** `grades/` holds each grader's scores and reasons. `rulings.draft.json` holds the draft ruling. Both graders agree here, so the scores and outcome are filled in; the reason and the accepted next step are left for the engineer.

**With your own history:** the graders are models you choose in `graders/graders.toml`, and their providers see the key (step 11).

**Say to the agent:** "Grade ARM-7 and show me where the graders disagree."

### 8. The engineer rules

**Why:** the graders advise; the engineer decides. A ruling needs every score, an outcome (useful, wrong or rightly inconclusive), a reason, and the next step the engineer accepts from the reply. Until the case is ruled, the report shows no headline result.

```sh
# Confirm the ruling with a reason and the accepted next step; this rebuilds the report
python3 -m backtest rule "$BACKTEST_DEMO_CASE" --by "demo reviewer" \
  --reason "Demo ruling: the fixture reply names the late seal and a first check." \
  --action "Swap the suction cup and rerun a tall stack."
# Show where each case stands, and its next step
python3 -m backtest status "$BACKTEST_DEMO_RUN/cases"
```

**What to look at:** `status` prints `ARM-7: done`.

**Say to the agent:** "Evidence 1. Useful: it named the late seal and said to check the cup first. I'd accept: swap the cup and rerun a tall stack." Later, after a break: "Where are we?"

## Read the outputs

Open these two files in the output folder's `cases/` folder:

- **`report.html`:** the result. It shows the graders' scores side by side, the engineer's ruling, what was held back and why, and the citation checks.
- **`fde-brief.md`:** a one-page summary a team could share with Alloy if it chose to.

Every page the demo produces is labelled a synthetic demonstration, and the headline begins "SYNTHETIC DEMONSTRATION". The reply and both grades are supplied fixtures, the graders are marked as fixed test graders, the reasons are `stub`, and the scores demonstrate report plumbing only. Use the example to understand the workflow, not to evaluate Alloy's quality.

To remove the demo's files afterwards, delete the output folder: `rm -r ../alloy-backtest-demo`.

For real incidents, follow the [runbook](../../RUNBOOK.md) and inspect the source evidence before accepting any result.
