#!/usr/bin/env python3
"""A grader adapter: reads the grading JSON on stdin, asks one model CLI, prints its JSON verdict.

  llm_grader.py claude [--model M]     uses `claude -p` (Claude Code), with no tools
  llm_grader.py codex  [--model M]     uses `codex exec` in a read-only sandbox

The model sees the key, the rubric, the question, the reply and the approved evidence text. It is the customer's
grader: whichever provider runs it sees the key.
"""
import json
import subprocess
import sys
import tempfile

PROMPT = """You are grading one reply from an AI debugging agent against an answer key, using the rubric below.
Grade only against the key and the evidence that was available at the decision time. Do not use tools.

# Rubric
{rubric}

# Answer key (never shown to the agent)
{key}

# The question the agent was asked
{question}

# What the agent could see (index of the approved evidence)
{snapshot_index}

# The approved evidence text ({evidence_note})
{evidence_text}

# The agent's reply
{reply}

Return only one JSON object, nothing else, in this shape:
{{"scores": {{"cause": 0-2, "evidence": 0-2, "fix": 0-2, "limits": 0-1, "cites": 0-1, "false_claims": <count>}},
  "reasons": {{"cause": "...", "evidence": "...", "fix": "...", "limits": "...", "cites": "...", "false_claims": "..."}},
  "outcome": "useful" | "wrong" | "rightly_inconclusive",
  "supports_claim": "yes" | "partly" | "no" | "unverified" | "none cited"}}
supports_claim: do the sources the reply cites say what it claims? Check against the evidence text above. Say
"unverified" when a claim rests on something you were not given, such as a recording measurement.
Each reason is one sentence that quotes or names what in the reply earned or lost the points."""


def main():
    provider = sys.argv[1]
    model = sys.argv[sys.argv.index("--model") + 1] if "--model" in sys.argv else None
    data = json.load(sys.stdin)
    data.setdefault("evidence", {})
    data.setdefault("evidence_note", "no evidence text supplied")
    data["evidence_text"] = "\n\n".join(f"## {name}\n{body}" for name, body in data["evidence"].items()) or "(none)"
    prompt = PROMPT.format(**data)
    if provider == "claude":
        cmd = ["claude", "-p", "--output-format", "text", "--tools", ""] + (["--model", model] if model else [])
        out = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=900)
    elif provider == "codex":
        with tempfile.TemporaryDirectory() as d:
            cmd = ["codex", "exec", "--skip-git-repo-check", "-s", "read-only", "-C", d] + (["-m", model] if model else []) + ["-"]
            out = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=900)
    else:
        sys.exit(f"unknown provider {provider}")
    if out.returncode:
        sys.exit(f"{provider} failed: {out.stderr[-400:]}")
    print(out.stdout)


if __name__ == "__main__":
    main()
