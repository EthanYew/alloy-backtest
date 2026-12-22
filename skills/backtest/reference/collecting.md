# Collecting records

Use the MCP servers or CLIs the team already has signed in. Write down in `scope.md` what you read and what you couldn't. Never ask for or store tokens.

| Tool | Fetch | Trust this time | Watch for |
| --- | --- | --- | --- |
| Jira | Issues in the agreed projects and dates, with comments and the changelog | The issue's created time and each comment's created time, to the minute | Imported issues: their created time is the import time. Use a date written in the ticket, as a whole day |
| Confluence | Pages in the agreed spaces, with **every version** | Each version's time | Read the version history; the current page alone leaks later edits |
| Slack | Messages and thread replies in the agreed channels | The message `ts`, to the second | Exports with dates only become whole days. Edited messages: use the original text if available, else note it |
| Git and GitHub | `backtest collect-git`: first-parent commits, every version of the named docs, PRs (`gh`), notes outside git, sections of a fix log | When each change landed on the branch (committer time of the first-parent commit) | A branch's commits weren't on the branch until they were merged; PR bodies can be edited until their last update |
| Recordings | MCAP files and their metadata sidecars | The file's own statistics record | The sidecar's `commit` is the code revision the robot ran |

Not collected by the prototype: ClickHouse rows and Grafana dashboards. If a case needs rows, export them up to the decision time, and note that later backfills can't be ruled out.

If a record has no usable time, still collect it with `time_basis` starting `unknown`: it can't be admitted, and the check step counts it so the team sees the gap.
