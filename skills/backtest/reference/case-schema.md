# Files and fields

## records.jsonl: one record per line

| Field | Required | Meaning |
| --- | --- | --- |
| `id` | yes | Unique, stable: `jira:ARM-7`, `jira:ARM-7:c1`, `confluence:<page>:v3`, `slack:<channel>:<ts>`, `gh:<sha>` |
| `source` | yes | `jira`, `confluence`, `slack`, `github` or `other` |
| `kind` | yes | `ticket`, `comment`, `page`, `message`, `reply`, `commit` or `pr` |
| `title` | yes | Ticket summary, page title, or channel and time for a message |
| `text` | yes | The body as written at that time |
| `earliest`, `latest` | yes | ISO times with an offset. The earliest and latest moment the record could have appeared. Equal when the minute is known; 00:00:00 to 23:59:59 when only the day is |
| `time_basis` | yes | Where the time came from: "Slack message timestamp", "date written on the ticket", "page version date". Start it with `unknown` if there is none |
| `parent` | for comments and replies | The `id` of the ticket or message it belongs to |
| `ref` | no | The key people use: `ARM-7`, a page title, a commit sha |
| `author` | no | |
| `version`, `space` | no | For pages |
| `labels` | no | For tickets: labels, and the issue type (Jira's "Bug", "Task"). Readiness uses them to skip feature requests |
| `closed` | no | When a ticket was closed, with an offset |
| `incident` | no | `true` marks a record as an incident candidate whatever its kind, such as a retrospective note |
| `gaps` | no | What wasn't collected for this record, such as comments past a page limit |

A page has one record per version. The cutoff keeps the newest version available at the decision time and marks older ones `superseded`.

## recordings.jsonl: written by `backtest index`

`id`, `path`, `sidecar`, `start`, `end` (from the MCAP statistics record), `commit` (from the sidecar), `size`.

## cases/<ID>/case.json

```json
{
 "case": "ARM-7",
 "mode": "live",
 "question_source": "Slack #stacker and Jira ARM-7, from the operator",
 "reported_time": {"value": "2027-03-09", "precision": "day", "basis": "the ticket's date"},
 "decision_time": {"value": "2027-03-09T15:30:00-07:00", "precision": "minute", "basis": "asked after the 13:00 recording"},
 "recordings": ["stack_1300", "stack_1510"],
 "answer": {"inconclusive_ok": false},
 "run": {"surface": "", "allowed_sources": [], "first_look": null, "retry_limit": 1, "budget_credits": null}
}
```

- `mode`: `live` for a case built and asked fresh; `archived-regrade` for a reply saved earlier and graded again. The report labels archived cases.
- `status` and `status_reason`, optional: `blocked` (no reply) or `unscorable` (the evidence couldn't be rebuilt).
- `waivers`, optional: `{"<recording id>": "<why the case holds without it>"}`. A named recording that can't be delivered blocks the bundle unless waived here.
- `synthetic`, optional: `true` for a made-up example. Every page then says it is a demonstration.

## cases/<ID>/key.md

Sections, each `## Name`: Cause; Evidence available at the decision time; Fix or next step; Limits; Acceptable conclusions; Expected sources (one bullet per ticket key or page title); Answer phrases (one regular expression per bullet, in backticks).

The package step refuses a payload that contains an answer phrase (unless a person kept that record) or a line of the Cause, Evidence, Fix, Limits or Acceptable sections word for word.

## Written by the steps

Each step reads the files before it and writes its own. Approval hashes everything that would be sent, so `verify` fails if any of it changes afterwards.

```mermaid
flowchart LR
  R["records.jsonl<br/>recordings.jsonl"] --> D["draft-case"] --> C["case.json<br/>question.md<br/>key.md"]
  C --> CU["cutoff"] --> AD["admissions.json"]
  AD --> L["leaks"] --> LJ["leaks.json"]
  LJ --> P["package"] --> A["ask/<br/>review.md"]
  A --> B["bundle"] --> BD["bundle/<br/>receipt.template.json"]
  BD --> AP["approve"] --> M["manifest.json"]
  M --> V["verify"] --> RE["reply.md<br/>receipt.json"]
  RE --> G["grade"] --> GR["grades/"]
  GR --> RP["report"] --> DR["rulings.draft.json<br/>report.html"]
  DR --> RU["rule"] --> RJ["rulings.json<br/>fde-brief.md"]
  M -.->|"hashes"| C
  M -.->|"hashes"| A
  M -.->|"hashes"| BD
  classDef cmd fill:#d8f0dc,stroke:#2e7d32,color:#000
  class D,CU,L,P,B,AP,V,G,RP,RU cmd
```

Green boxes are commands. `reply.md` and `receipt.json` are written by the person who asks Alloy, in a separate session.

| File | Step | Contents |
| --- | --- | --- |
| `interview.md`, `key.draft.md` | draft-case | The twelve questions pre-filled from the history, and a draft key. Only `key.md` is used |
| `admissions.json` | cutoff | Every record's status (`admitted`, `held`, `excluded`, `superseded`) and reason; recordings (`admitted`, `trim`, `excluded`, `missing`); the code revision |
| `leaks.json` | leaks | Flags, each with a `draft` and a person's `decision` and `note` |
| `ask/`, `payload_map.json` | package | The payload, and which records went into each file |
| `review.md` | package | One page to read before approving: what goes in, what was left out and why. Beside `ask/`, never in it |
| `bundle/` | bundle | `sdk-upload/`, `documents.zip`, `code.txt`, `inputs.json` (source files and their hashes), `check.json` (`ready_for_approval`, what is missing) |
| `receipt.template.json` | bundle | The fields to fill in after asking |
| `manifest.json` | approve | sha256 of the case files, the payload, the bundle, and the source recordings and sidecars; who approved, when |
| `reply.md` | the person who asks | Alloy's whole reply |
| `receipt.json` | the person who asks | What Alloy was given: who asked and when, surface, workspace, `fresh_context`, `later_sources_visible`, `code_access`, `recordings_uploaded`, `documents_attached`, `reply_saved_whole`, `conversation_ref`, `credits`, `manifest_sha256`. The handoff is unverified until every field is filled |
| `grades/<grader>.json` | grade | Scores, reasons, outcome, `supports_claim` (`yes`, `partly`, `no`, `unverified`, `none cited`), and `based_on`: hashes of the key, reply, question and payload. Earlier grades move to `grades/history/` |
| `rulings.draft.json` | report | Agreed criteria filled in, disputed ones empty with each grader's score; `reason`, `accepted_action`, `follow_up` to write. Written once, never overwritten; marked `stale` if the grades change |
| `rulings.json` | the engineer, via `rule` | Outcome, scores, reason, accepted action, follow-up, confirmed by name |
