"""Check, before anything else, that the tools a run needs are installed and signed in. Reads only; prints a fix for each gap.

Required: Python 3.11+ and git. Everything else depends on the team's sources (gh for GitHub, MCP servers for Jira,
Confluence and Slack), its recordings (the mcap CLI for compressed MCAP files) and its graders (graders.toml).
"""
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path


def run(*cmd, timeout=20):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout + p.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)


def checks(graders=None, mcp=True):
    rows = []
    add = lambda need, name, ok, detail, fix="": rows.append(dict(need=need, name=name, ok=ok, detail=detail, fix=fix))
    v = sys.version_info
    add("required", "Python 3.11+", v >= (3, 11), f"{v.major}.{v.minor}", "install Python 3.11 or newer")
    add("required", "git", bool(shutil.which("git")), shutil.which("git") or "not found", "install git")

    gh = shutil.which("gh")
    if gh:
        code, out = run("gh", "auth", "status")
        add("GitHub PRs and issues", "gh signed in", code == 0, out.splitlines()[1].strip() if code == 0 and len(out.splitlines()) > 1 else "not signed in",
            "run: gh auth login")
    else:
        add("GitHub PRs and issues", "gh", False, "not found", "install the GitHub CLI (cli.github.com), then gh auth login")

    claude = shutil.which("claude")
    if not mcp:
        pass
    elif claude:
        code, out = run("claude", "mcp", "list", timeout=60)
        lines = [l for l in out.splitlines() if ":" in l and ("✓" in l or "✗" in l or "connected" in l.lower() or "failed" in l.lower() or "auth" in l.lower())]
        for want in ("atlassian", "slack"):
            hit = [l for l in lines if want in l.lower()]
            ok = any("✓" in l or "connected" in l.lower() and "not" not in l.lower() for l in hit)
            add(f"{'Jira and Confluence' if want == 'atlassian' else 'Slack'} (if you use it)", f"{want} MCP server", ok,
                hit[0].strip()[:90] if hit else "not configured",
                "add it with claude mcp add, or connect it in claude.ai, then sign in with /mcp")
    else:
        add("Jira, Confluence, Slack (if you use them)", "claude CLI", False, "not found",
            "install Claude Code, or have your own agent read these tools")

    mcap = shutil.which("mcap")
    add("compressed MCAP recordings", "mcap CLI", bool(mcap), mcap or "not found (uncompressed files are trimmed without it)",
        "install from github.com/foxglove/mcap/releases")

    if graders and Path(graders).exists():
        conf = tomllib.loads(Path(graders).read_text())
        for name, g in conf.get("graders", {}).items():
            parts = g["command"].split() if isinstance(g["command"], str) else list(g["command"])
            cmd = next((p for p in parts if p.endswith(".py")), parts[0])
            found = (Path(graders).parent / cmd).exists() if cmd.endswith(".py") else shutil.which(cmd)
            add("grading", f"grader {name}: {cmd}", bool(found), "found" if found else "not found",
                f"install {cmd} and sign in, or edit {graders}")
        for cli in ("claude", "codex"):
            if any(cli in str(g.get("command", "")) or cli in name for name, g in conf.get("graders", {}).items()) and not shutil.which(cli):
                add("grading", f"{cli} CLI", False, "not found", f"install the {cli} CLI and sign in, or remove its grader")
    return rows


def main(x):
    rows = checks(x.graders)
    for r in rows:
        mark = "ok     " if r["ok"] else ("MISSING" if r["need"] == "required" else "missing")
        print(f"{mark} {r['name']:<28} {r['detail'][:60]:<60} [{r['need']}]" + ("" if r["ok"] else f"\n        fix: {r['fix']}"))
    bad = [r for r in rows if not r["ok"] and r["need"] == "required"]
    print("\nReady." if not bad else "\nFix the MISSING lines before starting.")
    print("Lowercase 'missing' lines matter only if your team uses that source, recording format or grader.")
    return 1 if bad else 0
