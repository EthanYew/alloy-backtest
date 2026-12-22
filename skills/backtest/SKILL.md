---
name: backtest
description: Build a frozen, customer-controlled test of Alloy (or another robotics debugging agent) from a team's own closed incidents. Use when a team wants to find which past incidents can become test cases, check whether its history is ready, package a case as it stood before the fix, prepare the upload for Alloy, or grade saved replies against an answer key the team approved.
---

# Backtest

Turn a team's closed incidents into cases Alloy can be asked about as if the fix hadn't happened yet, then grade the replies against keys the team wrote. The team controls every step and every key. Nothing here uploads to Alloy or calls it.

The scripts are in the `backtest/` package at the root of this plugin, two folders above this file. Run them as `python3 -m backtest <step>` from that root (Python 3.11+, standard library only). Each step reads and writes plain files, so a person can open and check any of them.

## Three contexts that never mix

| Context | Who | Sees | Never sees |
| --- | --- | --- | --- |
| Authoring | You and the team's engineer | All history, the fix, the key | n/a |
| Asking | A fresh session, or a person pasting into Alloy | Only `ask/` (question and approved evidence) and the bundle | The key, the grades, leak notes, this conversation |
| Grading | The graders the team chose | Reply, key, rubric, approved evidence | n/a |

You are the authoring context. Never paste a key, a cause or a fix into Alloy, and never ask Alloy from this conversation. Graders see the keys, so the team chooses which providers run them (`graders/graders.toml`).

## Stops for a person

Stop and wait for the team at each **STOP**. Some steps draft a decision for the engineer: a case's answers and key (`draft-case`), each leak flag's decision, and rulings where graders agree. A draft never counts until a person confirms it, and the scripts refuse to run on one: an unset decision time, a `key.draft.md` not yet saved as `key.md`, a draft note left in `question.md`, an undecided leak flag, or a ruling not confirmed with `rule`. Never confirm a draft yourself. Don't make any other decision for the team unless they ask you to; then label it "drafted by the agent; confirm before use".

## Steps

### 0. Check the setup
`python3 -m backtest doctor` checks Python, git, `gh`, the Jira, Confluence and Slack MCP servers, the `mcap` CLI and the graders, and prints a fix for each gap. Lowercase "missing" lines matter only for sources the team uses.

### 1. Survey and scope (STOP)
Every team keeps its history differently. Before collecting anything, find out where this team's incidents live, and don't assume a layout. Look at what's connected and ask the engineer:

- **Bug reports:** a tracker (Jira, GitHub Issues), a Slack channel for field or robot issues, a spreadsheet, or nothing formal. Which issue types or labels mark a bug or a field failure?
- **Discussion:** the channels or threads where faults were worked out.
- **Write-ups:** postmortems, root-cause pages, a running fix log in the repo, retrospectives outside git.
- **Fixes:** how a fix is linked to its report. Usually a commit or PR names the ticket ("Fixes #12", "ARM-7: ...").
- **Recordings:** the format (MCAP, rosbag, a custom log), where they are stored, and which metadata field holds the code revision (`commit`, `git_sha`, `software_version`, a build ID).
- **The team's own words:** how they write a cause or a fix ("culprit", "RCA", "swapped the harness").

Write `sources.md`: one row per kind of evidence, with where it lives, how to find an incident in it, and what you can't reach. Write `profile.json` with any labels and words the defaults miss:

```json
{"incident_labels": ["field-issue"], "ignore_labels": ["spike"], "cause_words": ["culprit was"], "fix_words": ["swapped"], "postmortem_words": ["debrief"]}
```

Each list adds to the defaults in `backtest/readiness.py`. Leave out any list the defaults cover.

Then agree, in writing, in `scope.md`:
- the projects, spaces, channels and repos to read, and the date range
- who will see what: the team's agent sees the history; graders see the keys; Alloy sees only approved `ask/` payloads
- the team's timezone offset, such as `+02:00`

See `reference/trust-and-privacy.md`.

### 2. Collect
**A git repository** (commits, tracked docs, pull requests, notes kept outside git) is collected by a script:

```
python3 -m backtest collect-git REPO --out git.jsonl --offset=+02:00 --prs --issues --docs 'docs/**/*.md'
```

Commits are always collected. Add only the flags `sources.md` calls for:
- `--prs` and `--issues` need `gh` signed in. Issues come with their comments and labels, timed to their last edit.
- `--docs` collects every version of those files.
- `--notes DIR` is for write-ups kept outside git: each file becomes an incident candidate, spanning the date in its name to its last change.
- `--sections DOC` is for a running fix log in the repo: one incident candidate per `## ` section.

**Other tools:** read each one through the MCP servers or CLIs the team already has. Write one JSON object per line to its own file, following `reference/case-schema.md`. `reference/collecting.md` lists what to fetch from Jira, Confluence, Slack and GitHub, and which time to trust for each.

Then join them: `cat git.jsonl jira.jsonl ... > records.jsonl`.

Rules that matter most:
- Every time has an offset. A record known only to the day gets `earliest` at 00:00:00 and `latest` at 23:59:59. Never invent a minute.
- Collect every version of a page, one record per version.
- Comments and replies get `parent`.

Index recordings: `python3 -m backtest index RECORDINGS_DIR --offset=+02:00 --out recordings.jsonl`. It expects `NAME/NAME.mcap` with a `*metadata*.json` sidecar, and reads the code revision from the sidecar's `commit`.

If the team's recordings aren't MCAP yet, discovery still works from a `recordings.jsonl` you write from their own session logs (`id`, `start`, `end` with offsets, `commit`; `path` empty). Only the cases they choose need exporting to MCAP, before step 8.

Check: `python3 -m backtest check records.jsonl --recordings recordings.jsonl`. Fix every PROBLEM. Show the team the NOTE lines: they say what wasn't collected.

### 3. Readiness and candidates (STOP)
`python3 -m backtest readiness records.jsonl --recordings recordings.jsonl --out readiness/ --profile profile.json`

A ticket is a candidate unless all its labels mark it as something else (a feature, docs). A commit or PR that names a ticket counts as its traceable fix. Each candidate is checked for a first report with a time, a written cause, a traceable fix, recordings, and the code revision. If fewer than five are eligible, the readiness report is the result: tell the team what to start capturing, and stop.

**Then read every candidate yourself, eligible or not**, before showing the team. The patterns are a first sort: they pass progress reviews and plans, miss short notes about real faults, and sometimes join two incidents from the same day. Write `readiness/shortlist.md`: the incidents (a fault, a cause found later, a fix), the rows to split, and the rows to drop, each with a one-line reason. Label it "drafted by the agent".

Show the team the shortlist, `candidates.md` and the verdict. If most eligible incidents ran uncommitted code (marked in the warnings), say so: Alloy would see the commit under the changes, not the code that ran.

The team picks one case to run end to end first, then adds more, up to about five. It can swap any out and add incidents nobody wrote up. If fewer than five are eligible, don't stop: the verdict says "ready for a one-case pilot". Run one case end to end, so the team sees the whole flow, and say plainly that one case says little about Alloy. Prefer incidents that were hard to solve, and include one where "can't tell yet" was the honest answer at the time.

### 4. Each case: record and key (STOP)
Pre-fill each chosen case first:

```
python3 -m backtest draft-case <row number or ref> --readiness readiness/readiness.json \
  --records records.jsonl --recordings recordings.jsonl --out cases/<ID> --profile profile.json
```

It writes `case.json` (the decision time left empty, with a suggestion), `question.md` (the first report as written), `interview.md` (the twelve questions, each with what the history says and where) and `key.draft.md`. Its drafts are often wrong about what was known when, and its expected sources and answer phrases are word-matching guesses. Then interview the engineer who worked the incident (`reference/interview.md`), going through `interview.md` together; doing all the cases in one sitting is quickest. Correct the files so that `cases/<ID>/` holds:
- `case.json`: reported time, decision time (with precision and basis), recordings, whether "inconclusive" is right
- `question.md`: the question as first asked, in the asker's words. No later knowledge.
- `key.md`: Cause, Evidence available at the decision time, Fix or next step, Limits, Acceptable conclusions, Expected sources, Answer phrases (regular expressions in backticks)

The engineer approves the key by saving the corrected `key.draft.md` as `key.md`, and sets the decision time. The key never leaves the authoring and grading contexts.

### 5. Cut off at the decision time
`python3 -m backtest cutoff cases/<ID> --records records.jsonl --recordings recordings.jsonl [--code-map code_map.json]`

Show the engineer the counts and every **held** record: same-day records whose order is unknown are held back, not guessed. Ask whether any held record was in fact known before the decision; if so, correct its time in `records.jsonl` with the basis, and rerun.

Recordings that run past the decision time are marked `trim`. The code revision comes from recording metadata; a `--code-map` substitution is stated in `admissions.json`.

### 6. Review leak flags (STOP)
`python3 -m backtest leaks cases/<ID> --records records.jsonl`

Every flag in `leaks.json` needs a person's `decision`: `keep` (valid knowledge at the time, such as an older ticket on the same fault) or `exclude` (it gives the answer away). Each flag comes with a `draft` decision and its reason. Walk the engineer through the drafts, then they confirm them in one pass with `--accept-drafts --by "<their name>"` (or only one kind: `--accept-drafts keep`), or set any decision by hand with a `note`. The scan is an aid; it never decides.

### 7. Package
`python3 -m backtest package cases/<ID> --records records.jsonl`
builds `ask/` from the allowlist and refuses it if key material is found, in the evidence or in `question.md` itself (the question is scanned too: it must be the words as first asked). It also writes `review.md` beside `ask/`, not in it: the question, what goes in, what was left out and why, the leak decisions, and the recordings and code.

### 8. Bundle
`python3 -m backtest bundle cases/<ID> --recordings recordings.jsonl [--drop-topics 'camera|image']`

`bundle/sdk-upload/` holds recordings and their metadata sidecars, checked against the storage SDK's rules. Each recording is checked against the file as it is now, not as it was indexed, and trimmed to the decision time if it runs past it; `--drop-topics` leaves matching topics out. Each changed sidecar records what was cut. Source files are never changed. Uncompressed MCAP is handled by the standard library; compressed chunks need the `mcap` CLI. Recordings that aren't MCAP yet must be exported first. Blurring faces in images that stay in is still manual. `bundle/documents.zip` holds the approved question and evidence for a chat attachment (at most 250 MB, kept 7 days). `bundle/code.txt` names the revision to pin.

The bundle also scans sidecar fields and MCAP metadata records for key text, and adds any hit to `leaks.json` for a decision; `exclude` strips that field or record on the next build. `bundle/check.json` says whether it is `ready_for_approval`: the format is right, no flag is undecided, and every recording the case names was delivered. A missing recording blocks it, unless the engineer waives it in `case.json` (`"waivers": {"<recording>": "<why the case holds without it>"}`). The upload inventory is added to `review.md`.

### 9. Approve (STOP)
The engineer reads `review.md`, including the upload inventory, opens any evidence file it raises a doubt about, and approves: `python3 -m backtest approve cases/<ID> --by "<their name>"`. Approval is the last step before asking, and covers the payload, the bundle, and the source recordings and sidecars the bundle was built from. Then `python3 -m backtest verify cases/<ID>` must pass. Any later change, including a recording replaced on disk, fails verification until the bundle is rebuilt and approved again.

### 10. Ask, in the asking context
Hand the bundle to the person who will ask, or to a fresh session that sees only the bundle. They run `verify`, ask once, and save Alloy's whole reply to `cases/<ID>/reply.md`. They fill in `cases/<ID>/receipt.json` from `receipt.template.json`: who asked and when, the surface and workspace, whether the session was fresh and whether later history was visible, how Alloy reached the code, whether the recordings were uploaded and the documents attached, whether the reply was saved whole, a link to the conversation, the credits, and the approved manifest's hash. Until it is complete, the report calls the handoff unverified. Asking is outside this prototype.

### 11. Grade, report and rule (STOP)
`python3 -m backtest grade cases/<ID> --graders graders/graders.toml --rubric skills/backtest/reference/rubric.md`
`python3 -m backtest report cases --records records.jsonl`

Graders get the key, the reply and the approved evidence text, so they can check whether a cited source says what the reply claims; they don't get recordings, so a claim resting on a recording is `unverified`. A regrade keeps the earlier grades in `grades/history/`, and a grade made before the key, reply, question or payload changed is shown as stale and set aside.

Open `cases/report.html` with the engineer. Graders' scores sit beside each other. The report step also writes `cases/<ID>/rulings.draft.json` once: criteria where every grader agrees are filled in, and disputed ones are empty, with each grader's score and reason beside them. It is never overwritten; if the grades change, it is marked stale. The engineer fills the gaps, writes the `reason` and the `accepted_action` (for `rightly_inconclusive`, the next check that would settle it), optionally a `follow_up` for Alloy, and confirms: `python3 -m backtest rule cases/<ID> --by "<their name>"`. That refuses while anything is empty or stale, writes `rulings.json`, and rebuilds the report. The headline appears only once an engineer has ruled. Blocked and unscorable cases are states, not zeros (`case.json` `status`).

`python3 -m backtest status cases` shows where every case stands and the next step, so a run can be picked up after a break.

`cases/fde-brief.md` is a one-page summary for an Alloy FDE, if the team chooses to share it.
