# Synthetic demo: a cup-stacking incident

**This is a workflow demonstration. No request is sent to Alloy and no model grades an answer.** The generator supplies fictional history, a prewritten reply and a case key. Both fixture graders return fixed scores.

## What the example shows

The fictional engineer asks:

> The arm has been dropping about one cup in five at the top of tall stacks since this morning. The 13:00 recording is attached. Why is it dropping cups, and what should we check first?

The decision time is 15:30. Backtest reconstructs the evidence available at that point:

| Evidence | Treatment |
| --- | --- |
| Timestamped discussion before 15:30 | Included. |
| An older ticket describing a similar fault | Included as legitimate prior knowledge. |
| A page edited after the incident | The version current at the decision time is used. |
| The incident ticket with only a calendar date | Held for review because its position within the day is unknown. |
| Later fix comments and the postmortem | Excluded. |
| A recording extending beyond 15:30 | Trimmed at 15:30 during bundle creation. |

The supplied reply suggests a worn suction cup or vacuum leak and a cup swap followed by another tall-stack run. It is illustrative text written into the fixture, not evidence of Alloy's performance.

## Run it

If you have not cloned the repository yet, follow the [setup commands](../../README.md#use-your-own-history) first.

Use Python 3.11+ and run these commands **from the repository root**. No package installation or accounts are needed. Choose a new output directory outside the checkout.

### 1. Generate and inspect the history

```sh
BACKTEST_DEMO_RUN=../alloy-backtest-demo
BACKTEST_DEMO_CASE="$BACKTEST_DEMO_RUN/cases/ARM-7"
python3 examples/demo/make_demo.py "$BACKTEST_DEMO_RUN"
python3 -m backtest index "$BACKTEST_DEMO_RUN/recordings" --offset=-07:00 --out "$BACKTEST_DEMO_RUN/recordings.jsonl"
python3 -m backtest check "$BACKTEST_DEMO_RUN/records.jsonl" --recordings "$BACKTEST_DEMO_RUN/recordings.jsonl"
python3 -m backtest readiness "$BACKTEST_DEMO_RUN/records.jsonl" --recordings "$BACKTEST_DEMO_RUN/recordings.jsonl" --out "$BACKTEST_DEMO_RUN/readiness"
```

Open `readiness/candidates.md` in the output directory. This fixture deliberately contains only one eligible case, so the verdict is "ready for a one-case pilot". The commands below run that one case end to end.

### 2. Apply the cutoff and review possible leaks

```sh
python3 -m backtest cutoff "$BACKTEST_DEMO_CASE" --records "$BACKTEST_DEMO_RUN/records.jsonl" --recordings "$BACKTEST_DEMO_RUN/recordings.jsonl"
python3 -m backtest leaks "$BACKTEST_DEMO_CASE" --records "$BACKTEST_DEMO_RUN/records.jsonl"
```

Read `leaks.json` in the case directory. The earlier discussion mentions a worn cup, which resembles the key but was known before the decision. The fixture's drafted decision keeps that legitimate historical clue. Confirm the demo decisions and build the review:

```sh
python3 -m backtest leaks "$BACKTEST_DEMO_CASE" --records "$BACKTEST_DEMO_RUN/records.jsonl" --accept-drafts --by "demo reviewer"
python3 -m backtest package "$BACKTEST_DEMO_CASE" --records "$BACKTEST_DEMO_RUN/records.jsonl"
```

Open `review.md` in the case directory. It lists the question, included evidence, held and excluded records, leak decisions, recordings and code metadata. The review remains separate from the files intended for Alloy.

### 3. Build the bundle, then approve

```sh
python3 -m backtest bundle "$BACKTEST_DEMO_CASE" --recordings "$BACKTEST_DEMO_RUN/recordings.jsonl" --drop-topics camera
python3 -m backtest approve "$BACKTEST_DEMO_CASE" --by "demo reviewer"
python3 -m backtest verify "$BACKTEST_DEMO_CASE"
```

Inspect `bundle/check.json`, `bundle/documents.zip` and `bundle/sdk-upload/`. This example drops the camera topic from both recordings. In a real case, choose topics based on what the question requires and what the team approves sharing. `review.md` now ends with the upload inventory. Approval comes after the bundle, so it covers the files that would be delivered and the source recordings they were built from.

In a real case, the person who asks Alloy then fills in `receipt.json` from `receipt.template.json`. The demo has no receipt, so its report calls the handoff unverified.

### 4. Exercise grading and the engineer's ruling

The reply already exists in the fixture. Use the fixed test graders:

```sh
python3 -m backtest grade "$BACKTEST_DEMO_CASE" --graders tests/fixtures/graders.toml --rubric skills/backtest/reference/rubric.md
python3 -m backtest report "$BACKTEST_DEMO_RUN/cases" --records "$BACKTEST_DEMO_RUN/records.jsonl"
```

Inspect `rulings.draft.json` in the case directory. In this fixture both graders agree, so the scores and outcome are filled; the reason and the accepted action are the engineer's to write. Confirm the demo ruling with them:

```sh
python3 -m backtest rule "$BACKTEST_DEMO_CASE" --by "demo reviewer" \
  --reason "Demo ruling: the fixture reply names the late seal and a first check." \
  --action "Swap the suction cup and rerun a tall stack."
python3 -m backtest status "$BACKTEST_DEMO_RUN/cases"
```

`rule` rebuilds the report and the brief.

## Read the outputs

Open `cases/report.html` and `cases/fde-brief.md` in the output directory. The report combines grading, engineer rulings and evidence checks. Before the ruling, it withholds a headline result; after the refresh, it shows the accepted outcome.

Every page the demo produces is labelled a synthetic demonstration, and the headline begins "SYNTHETIC DEMONSTRATION". The reply and both grades are supplied fixtures, the graders are marked as fixed test graders, the reasons are `stub`, and the scores demonstrate report plumbing only. Use the example to understand the workflow, not to evaluate Alloy's quality.

For real incidents, follow the [runbook](../../RUNBOOK.md) and inspect the source evidence before accepting any result.
