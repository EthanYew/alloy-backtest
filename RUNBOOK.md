# Runbook: from install to graded results

For a robotics team running Backtest on its own history with its own coding agent. Two people are involved:

- **The agent**: Claude Code (or another agent) with this plugin, signed in to the team's tools.
- **The engineer**: someone who worked the incidents. They make every decision the agent drafts.

The agent never decides for the engineer. Where the table says "Engineer", the agent stops and waits.

## The flow

Steps 0 to 3 happen once per team. Steps 4 to 12 repeat for each case. Green steps run on their own; orange steps stop for the engineer; step 10 happens in a separate session that has never seen the keys.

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

Times are for **one case end to end**, then for each further case. Steps marked *once* happen once per team; steps marked *each case* repeat for every case. **Engineer** is the engineer's hands-on time, which is what the team gives up; waiting on Alloy is counted separately, since the engineer can do other work meanwhile. **Agent** is time the agent or scripts run on their own. Rows marked *measured* were timed on a real repo (about 1,000 records, 400 recordings); the rest are estimates until friends' runs time them.

| # | Step | Agent does | Engineer does | Engineer | Agent | Output |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | Install *(once)* | Runs `doctor` | Installs, signs in, runs the demo | 10–20 min | 1 min | Plugin installed |
| 1 | Survey and scope *(once)* | Maps where incidents live; drafts the scope and profile | Corrects the map; approves what may be read | 10–20 min (5 on a rerun) | 5–10 min | `sources.md`, `profile.json`, `scope.md` |
| 2 | Collect *(once)* | Runs the git collector; reads other tools through MCP/CLI | Answers questions | 5 min | git: seconds (*measured*: 3 s); other tools: 15–60 min | `records.jsonl`, `recordings.jsonl` |
| 3 | Find candidates *(once)* | Runs readiness; reads every candidate; drafts a shortlist | Picks one to start, up to about five | 15–20 min | script: under 1 s (*measured*); reading: 20–30 min | `candidates.md`, `shortlist.md` |
| 4 | Write each case *(each case)* | Pre-fills the case, interview and key; interviews | Corrects the drafts, sets the decision time, approves the key | 15–25 min a case | 5 min a case | `cases/<ID>/` |
| 5 | Freeze *(each case)* | Runs the cutoff; shows held records | Says whether any held record was known in time | 5 min a case | seconds | `admissions.json` |
| 6 | Leak review *(each case)* | Runs the scan; drafts and explains each decision | Confirms the drafts or changes them | 2–5 min a case | seconds | `leaks.json` |
| 7 | Package *(each case)* | Builds the payload, scans it and the question, writes a review page | | | seconds | `ask/`, `review.md` |
| 8 | Bundle *(each case)* | Builds the upload; trims recordings to the decision time, drops chosen topics, scans metadata; checks it is complete | Exports non-MCAP recordings; blurs images that stay in; decides any metadata flag or waives a missing recording | 5–10 min a case | seconds | `bundle/`, `receipt.template.json` |
| 9 | Approve *(each case)* | Shows the review page with the upload inventory | Reads it, approves by name | 5 min a case | seconds | `manifest.json` |
| 10 | Ask Alloy *(each case)* | Nothing (it must not see this) | Runs `verify`, uploads, asks once, saves the reply, fills the receipt | 7–12 min a case, plus 10–20 min waiting | | `reply.md`, `receipt.json` |
| 11 | Grade *(each case)* | Runs both graders | | | 2–5 min a case | `grades/` |
| 12 | Rule and report *(each case)* | Builds the report; drafts rulings where graders agree | Fills disputed criteria, writes the reason and accepted action, confirms each ruling; decides what to share | 5 min a case, plus 15 min once | seconds | `report.html`, `rulings.json`, `fde-brief.md` |
| | **One case, end to end** | | | **1.5–2.5 hours** (100–145 min), plus 10–20 min waiting on Alloy | **1–2 hours** (50–110 min) | |
| | **Each further case** | | | **45–65 min**, plus 10–20 min waiting | about 10 min | |
| | Five cases | | | 4.5–7 hours (275–415 min), plus 50–100 min waiting | 1.25–2.5 hours (75–150 min) | |

**One case, end to end:**
- **Engineer:** about 2 hours hands-on (1.5–2.5). About 1–1.5 hours of it is spent once: installing, approving the scope, answering questions about the sources and picking incidents. The case itself takes 45–65 minutes, and 15–25 of those go on correcting the drafted case and key.
- **Waiting on Alloy:** 10–20 minutes, while the engineer can do other work.
- **Agent:** 1–2 hours, most of it collecting from Jira, Confluence and Slack and reading candidates. With only git and GitHub, collecting takes seconds.
- **Elapsed:** one working session, or two if the engineer splits setup from the case.

**Each further case** adds 45–65 minutes of the engineer's time and 10–20 minutes of waiting, because setup is already done. Five cases come to 4.5–7 hours over 1.5–2 working days. The engineer's steps can be split across days, but each case's steps 4 to 10 go in order.

**Smaller asks:**
- **Readiness report only** (steps 0 to 3): about an hour of the engineer's time.
- **With fewer than five eligible incidents:** the one case is a pilot of the flow, not a verdict on Alloy.

**What the first pilots should measure**, to replace these estimates: the engineer's hands-on minutes per step and per case, the waiting time on Alloy, how many held records the engineer re-timed, how many drafted decisions they changed, how many recordings needed export or a waiver, and the credits per case. `python3 -m backtest status cases` shows where every case stands.

## 0. Install (engineer, 10–20 minutes)

- Claude Code, and Python 3.11 or newer.
- The plugin: in Claude Code, `/plugin marketplace add EthanYew/alloy-backtest`, then `/plugin install alloy-backtest`. Or clone the repo and point the agent at `skills/backtest/SKILL.md`.
- Optional, by source:
  - `gh` signed in, for pull requests.
  - Atlassian and Slack MCP servers signed in, for Jira, Confluence and Slack.
- Graders: `claude` and `codex` CLIs signed in, or edit `graders/graders.toml` to use others. **Each grader's provider will see your answer keys.**
- Make a working folder outside your code repo, such as `~/backtest-runs/<team>/`. Everything Backtest writes goes there. Don't commit it to a public repo: it holds your history and your keys.
- Check the setup: `python3 -m backtest doctor`. It prints a fix for anything missing. Lowercase "missing" lines matter only for sources you use.
- Dry run first: `python3 examples/demo/make_demo.py demo-run` and the commands in the README. It needs no accounts.

Then tell the agent: "Run a backtest on our history with the backtest skill."

## 1. Survey and scope (agent maps; engineer approves)

Teams keep their history in different places, so the agent maps yours before collecting anything. It looks at what's connected, asks you, and writes `sources.md`, one row per kind of evidence:

| Evidence | Common places | What the agent asks |
| --- | --- | --- |
| Bug reports | Jira, GitHub Issues, a Slack channel for field or robot issues, a spreadsheet | Which issue types or labels mean a bug or a field failure? |
| Discussion | Slack threads, ticket comments | Which channels? |
| Write-ups | Confluence postmortems, a running fix log in the repo, notes outside git | Where does the cause get written down, if anywhere? |
| Fixes | Commits and PRs that name the ticket ("Fixes #12", "ARM-7: ...") | Do you link fixes to tickets? |
| Recordings | MCAP or rosbag files, on disk or in cloud storage | Which metadata field holds the code revision? |

It also writes `profile.json` with your own labels and words where the defaults miss them, such as a `field-issue` label or "culprit was". Each list adds to the defaults.

Keep `sources.md` and `profile.json`: on the next run, the agent starts from them and only asks what changed.

Then it drafts `scope.md`, and you correct it:

- **Sources:** which repos, docs, folders, projects, spaces and channels, and the date range.
- **Recordings:** where the session recordings live.
- **Timezone:** your UTC offset. Check daylight saving: it changes the offset partway through a year.
- **Who sees what:**
  - the agent sees everything in scope
  - graders see the keys
  - Alloy sees only what you approve in step 9

## 2. Collect (agent; engineer answers questions)

**Git and GitHub** is one command. It only reads: it changes nothing in your repo.

```
python3 -m backtest collect-git ~/code/robot --out git.jsonl --offset=+02:00 --prs --issues --docs 'docs/**/*.md'
```

Commits on the branch are always collected. The agent adds only the flags `sources.md` calls for:

| Flag | Collects | For a team that |
| --- | --- | --- |
| `--prs` | Pull requests, through `gh` | Reviews changes in PRs |
| `--issues` | Issues with comments and labels, timed to each one's last edit | Tracks bugs in GitHub Issues |
| `--docs` | Every version of those files | Keeps design notes or runbooks in the repo |
| `--notes DIR` | Files git doesn't track, each an incident candidate | Keeps write-ups outside git |
| `--sections DOC` | One incident candidate per `## ` section | Keeps a running fix log in one file |

**Jira, Confluence, Slack:** the agent reads them through your MCP servers, following `skills/backtest/reference/collecting.md`, and writes one file per source. A tracker or wiki Alloy doesn't connect to still helps discovery: the agent collects it as `source: other`. Then it joins them: `cat git.jsonl jira.jsonl > records.jsonl`.

**Recordings:**
- **If they're MCAP**, with a `*metadata*.json` sidecar that holds the `commit`: `python3 -m backtest index <folder> --offset=+02:00 --out recordings.jsonl`.
- **Otherwise** (rosbags, MCAP named differently, a custom log, files in cloud storage), the agent writes `recordings.jsonl` from whatever lists your sessions: `id`, `start`, `end` (with offsets) and `commit`, mapped from the field your team uses. That's enough for discovery. Only the chosen cases get exported, before step 8.

**Check:** `python3 -m backtest check records.jsonl --recordings recordings.jsonl`. The agent fixes every PROBLEM and shows you the NOTE lines, which say what wasn't collected.

## 3. Find candidates (agent drafts; engineer picks)

`python3 -m backtest readiness records.jsonl --recordings recordings.jsonl --out readiness/ --profile profile.json`

The script sorts candidates by pattern. A ticket is skipped only when all its labels mark it as something else, such as a feature request. A commit or PR that names a ticket counts as that ticket's fix. **The agent then reads every candidate**, eligible or not, and writes `readiness/shortlist.md`. The patterns pass progress reviews and miss short notes about real faults, so this reading matters. The shortlist marks:

- the incidents: a fault, a cause found later, and a fix
- rows the script merged that need splitting
- rows to drop, each with a reason
- cases where every recording ran uncommitted code, so Alloy can only be given the commit underneath it

**Pick one to start**, and take it end to end so you see the whole flow. Then add more, up to about five. Prefer incidents that were hard to solve. Include one where "can't tell from this yet" was the honest answer at the time. Add any incident nobody wrote up.

If fewer than five are eligible, the verdict reads "ready for a one-case pilot". Run that one case end to end as a pilot of the flow. The readiness report also says what to start capturing.

## 4. Write each case (agent drafts; engineer corrects and approves the key)

About 15–25 minutes for each case. If you're doing several, writing them in one sitting is quickest. The agent first pre-fills each case from the history:

```
python3 -m backtest draft-case <row number from candidates.md> --readiness readiness/readiness.json \
  --records records.jsonl --recordings recordings.jsonl --out cases/<ID> --profile profile.json
```

| File | Drafted from the history | You |
| --- | --- | --- |
| `case.json` | When it was reported, the recordings, and a suggested decision time: the end of the first recording after the report | Set **the decision time**: the moment you'd have wanted an answer, before anyone worked out the cause |
| `question.md` | The first report, as written | Cut it to the question as first asked, in the asker's words, and remove the draft note |
| `interview.md` | The 12 questions in `skills/backtest/reference/interview.md`, each with what the history says and where | Answer each one with the agent; the history is often wrong about what was known when |
| `key.draft.md` | The cause, the fix, older pages that share rare words with the incident, and candidate answer phrases | Correct it and save it as **`key.md`** |

The key has: the cause; what the evidence at the time could support; the next step; the limits; any other valid conclusions; the older tickets or pages a good answer should find; and the words that would give the answer away. Its expected sources and answer phrases are word-matching guesses: check every one.

Nothing runs on a draft. The cutoff refuses a case without a decision time or a `key.md`, and packaging refuses a `question.md` that still carries the draft note. The key never goes to Alloy.

## 5. Freeze at the decision time (agent runs; engineer checks)

`python3 -m backtest cutoff cases/<ID> --records records.jsonl --recordings recordings.jsonl`

Every record is admitted, excluded, superseded (an older version of a page) or **held**. A record is held when only its date is known and that date is the decision day, so its order on the day can't be told.

The agent shows you the held list. If you know one of them came before the decision, the agent corrects its time in `records.jsonl`, writes down why, and runs the cutoff again. A recording that runs past the decision time is marked to trim.

## 6. Leak review (engineer decides every flag)

`python3 -m backtest leaks cases/<ID> --records records.jsonl`

The scan flags admitted records that contain the key's answer phrases, and any write-up of a fix from near the incident. Each flag comes with a drafted decision and its reason:

- **`keep`** for knowledge the team really had at the time: an older ticket on the same fault, or a timestamped message from before the decision time.
- **`exclude`** when it gives the answer away: a write-up from around the incident, or a record naming the answer whose exact time isn't known.

Read the drafts in `leaks.json`. Change any you disagree with by setting its `decision` and `note`, then confirm the rest:

```
python3 -m backtest leaks cases/<ID> --records records.jsonl --accept-drafts --by "<your name>"
```

Each confirmed flag records who confirmed it. `--accept-drafts keep` confirms only the drafts that keep a record. Packaging refuses to run until every flag has a decision.

## 7. Package (agent)

```
python3 -m backtest package cases/<ID> --records records.jsonl
```

`ask/` is built only from what you admitted. The build refuses to finish if it finds text from the key.

It also writes `review.md` beside `ask/`, never in it. It shows the question, what goes in, what was left out and why, the leak decisions, and the recordings and code. The question is scanned too: if `question.md` holds text from the key, the package is refused until the question is the words as first asked. Don't approve yet: the bundle comes first, so approval covers what is actually delivered.

## 8. Bundle for Alloy (agent builds; engineer exports, blurs, and decides any flag)

`python3 -m backtest bundle cases/<ID> --recordings recordings.jsonl --drop-topics 'camera|image'`

| Item | What it is |
| --- | --- |
| `bundle/sdk-upload/` | Recordings and their metadata sidecars, checked against Alloy's storage rules: only `.mcap`, `.json` and `.yaml`, and one bad file fails the whole upload |
| `bundle/documents.zip` | The approved question and evidence, for a chat attachment (at most 250 MB; kept 7 days) |
| `bundle/code.txt` | The code revision to pin |

The bundle does two things to recordings, and never changes your source files:
- **Trims** any recording that runs past the decision time, checked against the file as it is now, not as it was indexed.
- **Drops** topics matching `--drop-topics`, such as camera images you'd rather not send.

Each changed recording's sidecar records what was cut. Uncompressed MCAP is handled directly. Compressed MCAP (zstd or lz4, the usual default) needs the `mcap` CLI; `doctor` says whether you have it.

It also scans every sidecar field and MCAP metadata record for text from the key, and adds any hit to `leaks.json`. Decide it like any other flag; `exclude` strips that field or record on the next build.

`bundle/check.json` says whether the bundle is `ready_for_approval`: the format passes, no flag is undecided, and every recording the case names was delivered. A missing recording blocks it. If the case holds without it, waive it in `case.json`, with the reason: `"waivers": {"stack_1300": "the 15:10 run shows the same drops"}`. The upload inventory is added to `review.md`.

Three things stay with you:
- **Export** recordings that aren't MCAP yet, then index them and run the bundle again.
- **Blur** anything sensitive in images you keep, such as faces.
- **Decide** any metadata flag, or waive a missing recording.

## 9. Approve (engineer signs)

Read `review.md`, including its upload inventory, and open any evidence file it raises a doubt about. Then:

```
python3 -m backtest approve cases/<ID> --by "<your name>"
python3 -m backtest verify cases/<ID>
```

Approval covers the payload, the bundle, and the source recordings and sidecars the bundle was built from. From here on, any change, including a recording replaced on disk, fails `verify` until you rebuild the bundle and approve again. `approve` refuses a bundle that isn't ready, or a payload that changed after the bundle was built.

## 10. Ask Alloy (engineer, in a separate session)

The agent that wrote the keys must not ask. Use one of these:
- Alloy's own interface, in a separate browser session.
- A fresh agent session that sees only `bundle/`.

Set up the context:
- **Code:** a private repo or branch pinned at `code.txt`. If Alloy is connected to your live GitHub repo, it will see `main` and every later fix.
- **Recordings:** upload `sdk-upload/`.
- **Text:** attach `documents.zip`.
- **Fresh workspace:** use one that hasn't seen later history, if you can.

Run `verify` first. Ask the question in `question.md` once. Save Alloy's whole reply to `cases/<ID>/reply.md`.

Copy `receipt.template.json` to `cases/<ID>/receipt.json` and fill in every field: who asked and when, the surface and workspace, whether the session was fresh and whether later history was visible, how Alloy reached the code, whether the recordings were uploaded and the documents attached, whether you saved the reply whole, a link to the conversation, the credits spent, and the hash from `manifest.json`. Until every field is filled, the report calls the handoff **unverified**: the receipt is the only record of what Alloy was actually given.

## 11. Grade (agent)

```
python3 -m backtest grade cases/<ID> --graders graders/graders.toml --rubric skills/backtest/reference/rubric.md
```

Each grader scores the reply against your key, using the rubric in `skills/backtest/reference/rubric.md`:

| Criterion | Points |
| --- | --- |
| Cause | 0 to 2 |
| Evidence | 0 to 2 |
| Fix | 0 to 2 |
| Limits | 0 to 1 |
| Cites | 0 to 1 |
| False claims | minus 1 each |

Each grader gives a reason for each score, and an outcome: `useful`, `wrong` or `rightly_inconclusive`. Graders get the approved evidence text, so they can check whether a cited source supports the claim; they don't get recordings, so a claim that rests on one is `unverified`. A grader that fails is recorded as failed, not hidden. Grading again keeps the earlier grades in `grades/history/`. A grade made before the key, reply, question or payload changed is shown as stale and left out.

## 12. Rule and report (engineer rules)

`python3 -m backtest report cases --records records.jsonl`

`cases/report.html` shows:
- the graders' scores side by side, and where they disagree
- what was held back, and the leak decisions
- the four citation questions:
  1. Does each cited source exist?
  2. Was it in the frozen history?
  3. Does it support the claim?
  4. Did the reply find the team's older knowledge?

**You rule on every case.** The report step writes `cases/<ID>/rulings.draft.json` for each graded case:
- Criteria where every grader agrees are filled in.
- Disputed criteria are left empty (`null`), with each grader's score and reason beside them.
- So is the outcome, if the graders differ.

Fill the empty ones, check the rest, and write:
- `reason`: why, in a sentence or two
- `accepted_action`: the next step you accept from the reply; for `rightly_inconclusive`, the check that would settle it
- `follow_up`, optional: what Alloy should have done differently

Then confirm:

```
python3 -m backtest rule cases/<ID> --by "<your name>"
```

It refuses while anything is empty, or while the draft is marked stale (the grades changed after it was written). It writes `rulings.json` with your name, and rebuilds the report and the brief. The draft is never overwritten by a later `report`.

The headline appears only once you've ruled: "Given the approved evidence, Alloy produced an engineer-accepted next step in X of Y completed cases; Z more were blocked or unscorable." A case Alloy never answered is marked `blocked` in its `case.json`, never scored as a zero.

`cases/fde-brief.md` is a one-page summary for a first call with Alloy: each case's outcome, your reason and accepted action, what evidence was held back or not supplied, and whether the handoff is verified. It holds no incident text beyond what you wrote in a ruling. Share it only if you choose to.

The demo is marked `"synthetic": true` in its `case.json`, and every page it produces says so.

## What was streamlined

These steps cut about 35–50 minutes of the engineer's time from each case, and 5–15 minutes from setup. Before them, a case took about 80–115 minutes of the engineer's time; now it takes 45–65. All of these are estimates until teams time real runs.

| Stage | Before | Now | Saves about, per case |
| --- | --- | --- | --- |
| 8. Trim and scrub recordings | By hand, per case | `bundle` trims to the decision time and drops chosen topics. Exporting to MCAP and blurring kept images stay manual | 12–18 min |
| 4. Interview and key | 12 questions answered from scratch | `draft-case` pre-fills the case, the interview and a draft key from the history; the engineer corrects them | 10 min |
| 6. Leak review | Every flag decided one by one | Each flag comes with a drafted decision and reason; the engineer confirms in one pass | 3–10 min |
| 12. Rulings | A ruling written for every case | Agreed criteria are pre-filled; the engineer fills only the disputed ones and confirms with `rule` | 5 min |
| 9. Reading the payload | Every file of every case | `review.md`: one page per case, then only the files it raises a doubt about | 5 min |
| 0–1. Setup | Find what's missing by trial | `doctor` checks tools and sign-ins; `sources.md` and `profile.json` carry over to the next run | 5–15 min once, more on reruns |

Not yet streamlined:
- **Asking Alloy** (step 10, 7–12 minutes of hands-on work a case, plus 10–20 waiting) is the largest remaining step. Automating it needs Alloy's own interfaces, so it waits for week one at Alloy. It would save about 5 minutes a case, and make the receipt automatic.
- **Collecting** from Jira, Confluence and Slack still takes the agent 15–60 minutes. It costs the engineer nothing.

Two steps should never be streamlined: the engineer approving each key, and asking Alloy from a session that has never seen the keys.

## Never

| Don't | Because |
| --- | --- |
| Paste a key, a grade or `leaks.json` into Alloy | They hold the answers |
| Ask Alloy from the session that wrote the keys | That session knows the answers |
| Commit the working folder to a public repo | It holds your history and your keys |
| Let the agent approve, rule or decide a leak flag unless you've asked it to draft one | Those decisions are yours, and a draft is marked as one until you confirm it |
