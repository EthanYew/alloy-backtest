# Collecting records

Use the MCP servers or CLIs the team already has signed in. Write down in `scope.md` what you read and what you couldn't. Never ask for or store tokens.

| Tool | Fetch | Trust this time | Watch for |
| --- | --- | --- | --- |
| Jira | Issues in the agreed projects and dates, with comments and the changelog. Put the issue type and labels in `labels` | The issue's created time and each comment's created time, to the minute | Imported issues: their created time is the import time. Use a date written in the ticket, as a whole day |
| Confluence | Pages in the agreed spaces, with **every version** | Each version's time | Read the version history; the current page alone leaks later edits |
| Slack | Messages and thread replies in the agreed channels | The message `ts`, to the second | Exports with dates only become whole days. Edited messages: use the original text if available, else note it |
| Git and GitHub | `backtest collect-git`: first-parent commits, every version of the named docs, PRs and issues (`gh`), notes outside git, sections of a fix log | When each change landed on the branch (committer time of the first-parent commit) | A branch's commits weren't on the branch until they were merged; PR bodies can be edited until their last update; an issue body edited after the fix spans to that edit |
| Recordings | MCAP files and their metadata sidecars | The file's own statistics record | The sidecar's `commit` is the code revision the robot ran. Teams name it differently (`git_sha`, `software_version`, a build ID): write it to `commit` in `recordings.jsonl`, and map build IDs to commits in a code map |
| Anything else | A tracker, a wiki or a spreadsheet Alloy doesn't connect to (Linear, Notion, Google Docs) | Its own version or edit history, if the MCP server gives one; otherwise the whole day, or `unknown` | Use `source: other`. It still helps discovery, and its text can go to Alloy in `documents.zip` |

Not collected by the prototype: ClickHouse rows and Grafana dashboards. If a case needs rows, export them up to the decision time, and note that later backfills can't be ruled out.

If a record has no usable time, still collect it with `time_basis` starting `unknown`: it can't be admitted, and the check step counts it so the team sees the gap.
