# Runbook: from install to graded results

For a robotics team running Backtest on its own history with its own coding agent. Two people are involved:

- **The agent**: Claude Code (or another agent) with this plugin, signed in to the team's tools.
- **The engineer**: someone who worked the incidents. They make every decision the agent drafts.

The agent never decides for the engineer. Where the table says "Engineer", the agent stops and waits.

## At a glance

Times are for one team choosing five cases; "a case" rows are multiplied by five in the total. **Engineer** is the engineer's hands-on time, which is what the team gives up; **Agent** is time the agent or scripts run on their own. Rows marked *measured* were timed on a real repo (about 1,000 records, 400 recordings); the rest are estimates until friends' runs time them.

| # | Step | Agent does | Engineer does | Engineer | Agent | Output |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | Install | Runs `doctor` | Installs, signs in, runs the demo | 10–20 min | 1 min | Plugin installed |
| 1 | Survey and scope | Maps where incidents live; drafts the scope and profile | Corrects the map; approves what may be read | 10–20 min (5 on a rerun) | 5–10 min | `sources.md`, `profile.json`, `scope.md` |
| 2 | Collect | Runs the git collector; reads other tools through MCP/CLI | Answers questions | 5 min | git: seconds (*measured*: 3 s); other tools: 15–60 min | `records.jsonl`, `recordings.jsonl` |
| 3 | Find candidates | Runs readiness; reads every candidate; drafts a shortlist | Picks about five | 15–20 min | script: under 1 s (*measured*); reading: 20–30 min | `candidates.md`, `shortlist.md` |
| 4 | Write each case | Pre-fills the case, interview and key; interviews | Corrects the drafts, sets the decision time, approves the key | 15–25 min a case | 5 min a case | `cases/<ID>/` |
| 5 | Freeze | Runs the cutoff; shows held records | Says whether any held record was known in time | 5 min a case | seconds | `admissions.json` |
| 6 | Leak review | Runs the scan; drafts and explains each decision | Confirms the drafts or changes them | 2–5 min a case | seconds | `leaks.json` |
| 7 | Package | Builds the payload and a review page | Reads the review page, approves by name | 5 min a case | seconds | `ask/`, `review.md`, `manifest.json` |
| 8 | Bundle | Builds the upload; trims recordings and drops chosen topics; checks it | Exports non-MCAP recordings; blurs images that stay in | 5–10 min a case | seconds | `bundle/` |
| 9 | Ask Alloy | Nothing (it must not see this) | Uploads, asks once, saves the reply | 15–30 min a case, mostly waiting | | `reply.md`, `receipt.md` |
| 10 | Grade | Runs both graders | | | 2–5 min a case | `grades/` |
| 11 | Rule and report | Builds the report; drafts rulings where graders agree | Fills disputed criteria, confirms each ruling; decides what to share | 5 min a case, plus 15 min | seconds | `report.html`, `rulings.json`, `fde-brief.md` |
| | **Total, five cases** | | | **5–8.5 hours** (315–505 min) | **1.25–2.5 hours** (75–150 min) | |

**End to end, five cases:**
- **Engineer:** about 1–1.5 hours once, plus about 50–85 minutes a case: **5–8.5 hours in all**, down from an estimated 8–13 before the drafting and trimming steps. Asking Alloy (step 9) is now the largest part of each case.
- **Agent:** about 1–2.5 hours, most of it collecting from Jira, Confluence and Slack and reading candidates.
- **Elapsed:** 1.5–2 working days. The engineer's steps can be split across days, but each case's steps 4 to 9 go in order.
- **Before Alloy is asked anything** (steps 0 to 8), the engineer spends about 3.5–5 hours. A team that only wants the readiness verdict stops after step 3: about an hour of the engineer's time.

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
  - Alloy sees only what you approve in step 7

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

**You pick about five.** Prefer incidents that were hard to solve. Include one where "can't tell from this yet" was the honest answer at the time. Add any incident nobody wrote up.

If fewer than five are eligible, stop here: the readiness report is your result, and it says what to start capturing.

## 4. Write each case (agent drafts; engineer corrects and approves the key)

About 15–25 minutes for each case. Doing all five in one sitting is quickest. The agent first pre-fills each case from the history:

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

## 7. Package and approve (engineer signs)

```
python3 -m backtest package cases/<ID> --records records.jsonl
```

`ask/` is built only from what you admitted. The build refuses to finish if it finds text from the key.

It also writes `review.md` beside `ask/`, never in it. It shows the question, what goes in, what was left out and why, the leak decisions, and the recordings and code. Read it, open any evidence file it raises a doubt about, then:

```
python3 -m backtest approve cases/<ID> --by "<your name>"
python3 -m backtest verify cases/<ID>
```

From here on, any edit fails `verify` until you approve again.

## 8. Bundle for Alloy (agent builds; engineer exports and blurs if needed)

`python3 -m backtest bundle cases/<ID> --recordings recordings.jsonl --drop-topics 'camera|image'`

| Item | What it is |
| --- | --- |
| `bundle/sdk-upload/` | Recordings and their metadata sidecars, checked against Alloy's storage rules: only `.mcap`, `.json` and `.yaml`, and one bad file fails the whole upload |
| `bundle/documents.zip` | The approved question and evidence, for a chat attachment (at most 250 MB; kept 7 days) |
| `bundle/code.txt` | The code revision to pin |

The bundle does two things to recordings, and never changes your source files:
- **Trims** any recording marked `trim` to the decision time.
- **Drops** topics matching `--drop-topics`, such as camera images you'd rather not send.

Each changed recording's sidecar records what was cut. Uncompressed MCAP is handled directly. Compressed MCAP (zstd or lz4, the usual default) needs the `mcap` CLI; `doctor` says whether you have it.

Two things stay with you:
- **Export** recordings that aren't MCAP yet, then index them and run the bundle again.
- **Blur** anything sensitive in images you keep, such as faces.

## 9. Ask Alloy (engineer, in a separate session)

The agent that wrote the keys must not ask. Use one of these:
- Alloy's own interface, in a separate browser session.
- A fresh agent session that sees only `bundle/`.

Set up the context:
- **Code:** a private repo or branch pinned at `code.txt`. If Alloy is connected to your live GitHub repo, it will see `main` and every later fix.
- **Recordings:** upload `sdk-upload/`.
- **Text:** attach `documents.zip`.
- **Fresh workspace:** use one that hasn't seen later history, if you can.

Ask the question in `question.md` once. Save Alloy's whole reply to `cases/<ID>/reply.md`. In `cases/<ID>/receipt.md`, write the time, the surface you used and the credits spent.

## 10. Grade (agent)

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

Each grader gives a reason for each score, and an outcome: `useful`, `wrong` or `rightly_inconclusive`. A grader that fails is recorded as failed, not hidden.

## 11. Rule and report (engineer rules)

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

Fill the empty ones, check the rest, then confirm:

```
python3 -m backtest rule cases/<ID> --by "<your name>"
```

It refuses while anything is empty, and writes `rulings.json` with your name.

The headline appears only once you've ruled: "Given the approved evidence, Alloy produced an engineer-accepted next step in X of Y completed cases; Z more were blocked or unscorable." A case Alloy never answered is marked `blocked` in its `case.json`, never scored as a zero.

`cases/fde-brief.md` is a one-page summary, with no incident text, for a first call with Alloy. Share it only if you choose to.

## What was streamlined

The engineer's time for five cases was estimated at 8–13 hours before these steps. With them it is about 5–8.5. Both are estimates until teams time real runs.

| Stage | Before | Now | Saves about |
| --- | --- | --- | --- |
| 8. Trim and scrub recordings | By hand, per case | `bundle` trims to the decision time and drops chosen topics. Exporting to MCAP and blurring kept images stay manual | 1–1.5 hours |
| 4. Interview and key | 12 questions answered from scratch | `draft-case` pre-fills the case, the interview and a draft key from the history; the engineer corrects them | 50 min |
| 6. Leak review | Every flag decided one by one | Each flag comes with a drafted decision and reason; the engineer confirms in one pass | 15–50 min |
| 11. Rulings | A ruling written for every case | Agreed criteria are pre-filled; the engineer fills only the disputed ones and confirms with `rule` | 25 min |
| 7. Reading the payload | Every file of every case | `review.md`: one page per case, then only the files it raises a doubt about | 25 min |
| 0–1. Setup | Find what's missing by trial | `doctor` checks tools and sign-ins; `sources.md` and `profile.json` carry over to the next run | 5–15 min, more on reruns |

Not yet streamlined:
- **Asking Alloy** (step 9, 15–30 minutes a case) is the largest remaining step. Automating it needs Alloy's own interfaces, so it waits for week one at Alloy. It would bring the total to about 4–7 hours.
- **Collecting** from Jira, Confluence and Slack still takes the agent 15–60 minutes. It costs the engineer nothing.

Two steps should never be streamlined: the engineer approving each key, and asking Alloy from a session that has never seen the keys.

## Never

| Don't | Because |
| --- | --- |
| Paste a key, a grade or `leaks.json` into Alloy | They hold the answers |
| Ask Alloy from the session that wrote the keys | That session knows the answers |
| Commit the working folder to a public repo | It holds your history and your keys |
| Let the agent approve, rule or decide a leak flag unless you've asked it to draft one | Those decisions are yours, and a draft is marked as one until you confirm it |
