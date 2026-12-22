# Who sees what

```mermaid
flowchart LR
  H[("History in scope")] --> AU["Authoring:<br/>the team's agent and engineer<br/>sees history and keys"]
  AU -->|"approved bundle only"| AL["Asking:<br/>Alloy, in a separate session<br/>never sees keys or grades"]
  AU -->|"key, rubric,<br/>approved evidence"| GR["Grading:<br/>chosen graders<br/>see the keys"]
  AL -->|"reply"| GR
  GR -->|"scores, disagreements"| EN["The engineer rules"]
  EN -->|"only if the team chooses"| FDE["Alloy FDE:<br/>fde-brief.md"]
```

| Party | Sees | Why |
| --- | --- | --- |
| The team's own agent (the authoring context) | Everything collected in scope, and the keys | It builds the cases. It runs under the team's account and its provider's terms |
| The graders | Reply, key, rubric, approved evidence | They score the reply. Each grader's provider sees the keys: pick providers the team already trusts with this data |
| Alloy | Only the approved `ask/` payload and bundle, once a person uploads or attaches it | It answers the question. It never sees keys, grades or leak notes |
| An Alloy FDE | `fde-brief.md`, if the team chooses to share it | |

"Customer-controlled" means the team decides scope, keys, admissions and rulings, and can audit every file. It does not mean neutral: graders are models with their own blind spots, which is why the report shows where two graders disagree and an engineer rules.

## Before anything leaves the team
- `verify` passes for the case.
- The bundle check passes.
- A person has read `ask/`.

## Keep out of any shared copy
Keys, grades, `leaks.json`, `records.jsonl`, and anything personal in the history. Share the report only if the team agrees.
