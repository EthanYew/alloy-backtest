# Alloy Backtest

**Would Alloy have given your team a useful next step on an incident you already solved?**

Backtest helps your engineer and coding agent reconstruct the question, recordings and team knowledge available **before the cause was known**, then review Alloy's reply against an engineer-approved answer key. Use it to make an Alloy trial decision from cases your team can judge.

**Status:** an engineer-assisted prototype. Case preparation and reporting run locally; a person uploads the case to Alloy and saves its reply.

## How it works

| Stage | Backtest and your coding agent | Your engineer |
| --- | --- | --- |
| **1. Find incidents** | Collect scoped history, suggest candidates and flag missing evidence. | Approve access and choose cases. |
| **2. Define success** | Draft the question, suggested decision time and key. | Correct the drafts and decide what would have helped. |
| **3. Prepare evidence** | Apply the cutoff, hold uncertain records and flag possible answer leaks. | Resolve uncertainties and approve the evidence. |
| **4. Ask Alloy** | Produce a document ZIP, prepared MCAP files and available code-revision metadata. | Establish a separate Alloy context, provide the intended code and evidence, ask once, and save the reply. |
| **5. Judge the result** | Run chosen graders; assemble scores, disagreements and citation checks. | Decide whether the answer was useful, wrong or appropriately inconclusive. |

Outputs include a **readiness report**, **case review and upload bundle**, and **HTML results report with a brief for Alloy**. Cases you mark blocked or unscorable remain visible in the report.

## See the workflow

[Run the synthetic demo](examples/demo/README.md): one incident, two recordings, and a cup-stacking arm. Earlier knowledge stays available; later fixes are excluded in this example.

It needs Python 3.11+ and no accounts. A supplied reply and fixed graders demonstrate the workflow: **no Alloy request or model grading occurs**.

## Use your own history

You need an engineer who worked the incidents, recoverable historical evidence, and an Alloy environment whose context you can control.

```sh
git clone https://github.com/EthanYew/alloy-backtest.git
cd alloy-backtest
python3 -m backtest doctor
```

Point your agent at [the backtest skill](skills/backtest/SKILL.md) and say:

> Run a backtest on our history. Start by mapping the sources and proposing a scope for me to approve.

Run module commands from the checkout; keep history and keys in a separate run directory. The [runbook](RUNBOOK.md) covers each step, review points and Claude Code plugin installation.

The guided workflow aims for about **five eligible cases**; with fewer, it runs **one case end to end** as a pilot of the flow. For five cases, the planning estimate is **4.5–7 hours of the engineer's hands-on time, plus 1–1.5 hours waiting on Alloy, over 1.5–2 days**; this is not a measured customer result. A readiness assessment can be used on its own. `python3 -m backtest status RUN` shows where each case stands.

## Current coverage

- **Collection:** git and GitHub are scripted. Your agent collects Jira, Confluence and Slack through existing tools. ClickHouse rows and Grafana dashboards are not collected.
- **Recordings:** MCAP trimming and topic filtering are implemented. Compressed MCAP needs the `mcap` CLI; other formats need export. Isolating the intended source code is manual.
- **Grading:** configurable commands. The supplied adapters receive the key, question, reply and the approved evidence text; recordings are not sent to graders, so claims resting on them are marked unverified. Grades are tied to the inputs they used and shown as stale if those change. The engineer makes the final judgement, with a reason and an accepted next action.

The bundle checks that every named recording was delivered (or waived with a reason) and scans recording metadata for answer text, and approval covers the bundle and its source files. The prototype does not verify ingestion or enforce isolation inside Alloy: the person who asks records what Alloy was given in `receipt.json`, and the report calls the handoff unverified until they do.

## Data and control

Your authoring agent sees scoped history and answer keys; chosen grader providers also receive the keys. Keep keys and review notes out of the asking context.

See [trust and privacy](skills/backtest/reference/trust-and-privacy.md), the [case schema](skills/backtest/reference/case-schema.md), and the [rubric](skills/backtest/reference/rubric.md).

## Development

Core: Python 3.11+, standard library. Collection and grading may require additional tools or accounts.

Tests: `python3 -m unittest discover tests`.

MIT. See [LICENSE](LICENSE).
