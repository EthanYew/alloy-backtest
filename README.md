# Alloy Backtest

**Would Alloy have helped on an incident your team has already solved? Backtest gives Alloy only what your team knew at the time, then checks its answer against what the team found out later.**

## What it is

Backtest is a skill and a set of local Python scripts for your coding agent, such as Claude Code. Together they turn a robotics incident your team has already solved into a fair test of Alloy's debugging agent.

For each incident, Backtest:

1. **rebuilds the moment the team needed an answer:** the question as first asked, plus the recordings, chat, tickets, pages and code revision that existed then.
2. **holds back everything learned later**, such as the fix commit, the postmortem and later edits to pages. The engineer turns those into an answer key.
3. **packages the frozen case for Alloy.** A person asks Alloy once and saves its whole reply.
4. **grades the reply against the key** with two independent graders. Your engineer then rules whether the reply was useful, wrong or rightly inconclusive.

```mermaid
flowchart LR
  subgraph before["Known before the decision time"]
    direction TB
    Q["The question,<br/>as first asked"]
    E["Recordings, chat,<br/>older tickets and pages,<br/>the code revision"]
  end
  subgraph after["Learned after it"]
    direction TB
    F["Fix commits,<br/>postmortem, later edits"]
  end
  Q --> A["Alloy answers once,<br/>in a separate session"]
  E --> A
  F --> K["Engineer's<br/>answer key"]
  A --> G["Two graders score<br/>the reply against the key"]
  K --> G
  G --> R["Engineer rules:<br/>useful, wrong or<br/>rightly inconclusive"]
```

## The problem it solves

A robotics team trying Alloy wants to know one thing: would it have helped us? The usual ways of finding out don't answer that.

- **On a live bug**, nobody knows the right answer yet, so nobody can judge the reply.
- **On a solved bug**, Alloy can read the fix: the closing commit, the postmortem, the edited wiki page. A right answer may only be hindsight.
- **Setting up a fair test by hand** means gathering the recordings and messages as they stood, keeping every trace of the fix out, and writing down what a good answer looks like. That is slow and easy to get wrong, and each team ends up doing it its own way.

Backtest makes the fair test repeatable. A script decides what was known at the decision time; it doesn't rely on memory. Anything it can't place in time is held for a person to decide. Your engineer approves every key, every leak decision and every ruling, and every file can be audited.

## Who it's for

- **Robotics teams deciding whether to adopt Alloy.** The engineer who worked the incidents makes the judgement calls, and their coding agent does the gathering and checking.
- **Alloy's forward-deployed engineers (FDEs)**, who run a prospect's recent incidents through Alloy during a trial. Backtest gives them the same package and a one-page brief every time, so each trial doesn't need its own setup.

## What you get

- **A readiness report:** which of your incidents can be tested, and what evidence each one lacks. It is useful on its own, before Alloy is involved.
- **A frozen case per incident**, approved by your engineer. It holds the question, the admitted evidence, recordings trimmed to the decision time and the code revision. It also records everything held back, and why.
- **A judged result:** both graders' scores side by side, where they disagree, citation checks, and your engineer's ruling with a reason and an accepted next step.
- **A one-page brief for Alloy**, which you share only if you choose.

## How long it takes

**One case, end to end, takes about 2 hours of an engineer's hands-on time (1.5–2.5 hours), plus 10–20 minutes waiting on Alloy's reply.** Most of that time is spent once: installing, approving what may be read, and picking incidents. **Each further case adds about 45–65 minutes.**

| | Engineer, hands-on | Waiting on Alloy | Agent, on its own |
| --- | --- | --- | --- |
| **One case, end to end** | **1.5–2.5 hours** | 10–20 min | 1–2 hours |
| Each further case | 45–65 min | 10–20 min | about 10 min |
| A five-case trial | 4.5–7 hours, over 1.5–2 days | 50–100 min | 1.25–2.5 hours |

These are planning estimates, not yet measured on a customer's run. The [runbook](RUNBOOK.md#at-a-glance) breaks them down step by step. If you only want the readiness report, it takes about an hour of the engineer's time.

## How it works

| Stage | Backtest and your coding agent | Your engineer |
| --- | --- | --- |
| **1. Find incidents** | Collect scoped history, suggest candidates and flag missing evidence. | Approve access and choose cases. |
| **2. Define success** | Draft the question, suggested decision time and key. | Correct the drafts and decide what would have helped. |
| **3. Prepare evidence** | Apply the cutoff, hold uncertain records and flag possible answer leaks. | Resolve uncertainties and approve the evidence. |
| **4. Ask Alloy** | Produce a document ZIP, prepared MCAP files and available code-revision metadata. | Establish a separate Alloy context, provide the intended code and evidence, ask once, and save the reply. |
| **5. Judge the result** | Run chosen graders; assemble scores, disagreements and citation checks. | Decide whether the answer was useful, wrong or appropriately inconclusive. |

Cases you mark blocked or unscorable stay visible in the report; they are never scored as zero.

**Status:** an engineer-assisted prototype. Case preparation and reporting run locally. A person uploads the case to Alloy and saves its reply.

## See the workflow

[Run the synthetic demo](examples/demo/README.md). It takes one made-up incident, a cup-stacking arm with two recordings, through every step in a few minutes, and explains what each step is for. Earlier knowledge stays available; later fixes are excluded.

It needs Python 3.11+ and no accounts. A supplied reply and fixed graders stand in for Alloy and the models: **no request is sent to Alloy and no model grades anything.**

## Use your own history

You need an engineer who worked the incidents, recoverable historical evidence, and an Alloy environment whose context you can control.

```sh
git clone https://github.com/EthanYew/alloy-backtest.git
cd alloy-backtest
python3 -m backtest doctor
```

Then point your agent at [the backtest skill](skills/backtest/SKILL.md), or install it as a Claude Code plugin (see the [runbook](RUNBOOK.md#0-install)). Keep history and keys in a working folder outside your code repo.

Start with **one case end to end**, then add more: about five gives a fuller picture. With fewer than five eligible incidents, the one case is a pilot of the flow, not a verdict on Alloy.

## Talking to the agent

You don't run the scripts yourself. You talk to the agent: it runs each step, shows you what it found, and stops whenever a decision is yours. Some things to say:

| To | Say |
| --- | --- |
| Start a run | "Run a backtest on our history. Start by mapping the sources and proposing a scope for me to approve." |
| Only check readiness | "Is our history ready for a backtest? Just the readiness report for now; don't build any cases." |
| Narrow the scope | "Only read Jira project ARM and #stacker, from January to March." |
| Pick a case | "Start with ARM-7. Draft the case and walk me through the interview." |
| Review what's held back | "Show me the held records and the leak flags for ARM-7, with your drafted decisions." |
| Prepare the upload | "Build the bundle for ARM-7 and leave out the camera topics." |
| Approve | "I've read the review page. Approve ARM-7 as Dev." |
| Rule | "Show me where the graders disagree on ARM-7, then I'll rule." |
| Resume after a break | "Where are we? Pick up where we left off." |

A typical exchange, at the step where the evidence is frozen:

> **Agent:** 6 records admitted, 3 excluded and 2 held. The held ones are the ARM-7 ticket and "Swapped the cup, testing now", both dated 9 March with no time. Were either known before 15:30?
>
> **You:** The ticket was filed that morning. The swap came after we asked.
>
> **Agent:** I've timed the ticket to the morning, with your recollection as the basis, and left the swap held. The 15:10 recording runs past 15:30, so it will be trimmed.

The [runbook](RUNBOOK.md) has an example exchange for every step.

## Current coverage

- **Collection:** git and GitHub are scripted. Your agent collects Jira, Confluence and Slack through existing tools. ClickHouse rows and Grafana dashboards are not collected.
- **Recordings:** MCAP trimming and topic filtering are implemented. Compressed MCAP needs the `mcap` CLI; other formats need export. Isolating the intended source code is manual.
- **Grading:** configurable commands. The supplied adapters receive the key, question, reply and the approved evidence text; recordings are not sent to graders, so claims resting on them are marked unverified. Grades are tied to the inputs they used and shown as stale if those change. The engineer makes the final judgement, with a reason and an accepted next action.

The bundle checks that every named recording was delivered (or waived with a reason) and scans recording metadata for answer text, and approval covers the bundle and its source files. The prototype does not verify ingestion or enforce isolation inside Alloy: the person who asks records what Alloy was given in `receipt.json`, and the report calls the handoff unverified until they do.

## Data and control

```mermaid
flowchart LR
  H[("Your history,<br/>in scope")] --> AU["Your agent and engineer<br/>(authoring)"]
  AU -->|"approved bundle only"| AL["Alloy<br/>(separate session)"]
  AU -->|"answer key"| GR["Graders"]
  AL -->|"reply"| GR
  GR -->|"scores and disagreements"| EN["Your engineer rules"]
  EN -->|"if you choose"| FDE["Alloy FDE:<br/>fde-brief.md"]
```

Your authoring agent sees scoped history and answer keys. The grader providers you choose also receive the keys. Alloy sees only the approved bundle. Keep keys and review notes out of the asking context.

See [trust and privacy](skills/backtest/reference/trust-and-privacy.md), the [case schema](skills/backtest/reference/case-schema.md), and the [rubric](skills/backtest/reference/rubric.md).

## Development

Core: Python 3.11+, standard library. Collection and grading may require additional tools or accounts.

Tests: `python3 -m unittest discover tests`.

MIT. See [LICENSE](LICENSE).
