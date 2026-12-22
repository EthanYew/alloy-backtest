"""Build the ask payload from an allowlist, record hashes, and verify them before asking.

ask/ holds only: question.md, index.md, evidence/*.md (admitted records), code.txt, recordings.txt.
It is built from the admission decisions and never copies the key, the grades or the leak notes.
After it is built, the payload is scanned for key material and the build fails on any hit.
"""
import collections
import datetime as dt
import json
import re
import shutil
from pathlib import Path

from . import leaks
from .common import order, read_json, section, sha256, slug, t, write_json

HASHED = ["case.json", "question.md", "key.md", "admissions.json", "leaks.json", "payload_map.json"]
FORBIDDEN = re.compile(r"(?i)answer key|key\.md|leaks\.json|grades?/")


def render(records, adm, drop):
    """One markdown file per ticket (with its admitted comments), page, or Slack thread."""
    ok = {r["id"] for r in records if adm["records"].get(r["id"], {}).get("status") == "admitted" and r["id"] not in drop}
    kids = collections.defaultdict(list)
    for r in records:
        if r.get("parent") and r["id"] in ok:
            kids[r["parent"]].append(r)
    files = {}
    for r in records:
        if r["id"] not in ok or r.get("parent"):
            continue
        when = r["earliest"][:10] if r["latest"][:10] == r["earliest"][:10] else f"this version existed by {r['latest'][:10]}"
        head = f"# {r.get('ref') or r['title']}: {r['title']}" if r["kind"] in ("ticket", "pr") else f"# {r['title']}"
        lines = [head, "", f"Source: {r['source']} {r['kind']}. Dated {when}." + (f" Author: {r['author']}." if r.get("author") else ""), "", r["text"].strip()]
        if kids[r["id"]]:
            lines += ["", "## Replies" if r["source"] == "slack" else "## Comments", ""]
            for k in sorted(kids[r["id"]], key=lambda k: t(k["earliest"])):
                lines.append(f"- {k.get('author', '?')}, {k['earliest'][:10]}: {k['text'].strip()}")
        name = f"{r['source']}-{slug(r.get('ref') or r['title'])}.md"
        files[name] = (r, "\n".join(lines) + "\n", [r["id"]] + [k["id"] for k in kids[r["id"]]])
    return files


def build(case_dir, records):
    if "drafted by the agent" in (case_dir / "question.md").read_text():
        raise SystemExit(f"{case_dir / 'question.md'} is still the agent's draft: cut it to the asker's words and remove the draft note")
    if leaks.undecided(case_dir):
        raise SystemExit(f"{len(leaks.undecided(case_dir))} leak flags still need a decision in {case_dir / 'leaks.json'}")
    q_out = [f for f in read_json(case_dir / "leaks.json", {"flags": []})["flags"] if f["record"] == leaks.QUESTION and f.get("decision") == "exclude"]
    if q_out:
        raise SystemExit(f"the question carries key text ('{q_out[0]['match']}'): edit {case_dir / 'question.md'} to the words as first asked, "
                         "then run leaks again")
    adm = read_json(case_dir / "admissions.json")
    ask = case_dir / "ask"
    if ask.exists():
        shutil.rmtree(ask)
    (ask / "evidence").mkdir(parents=True)
    shutil.copy(case_dir / "question.md", ask / "question.md")
    files = render(records, adm, leaks.excluded(case_dir))
    for name, (_, body, _ids) in files.items():
        (ask / "evidence" / name).write_text(body)
    write_json(case_dir / "payload_map.json", {name: ids for name, (_, _b, ids) in files.items()})
    idx = ["# Evidence available at the decision time", "", "| File | Source | Dated |", "| --- | --- | --- |"]
    for name, (r, _b, _ids) in sorted(files.items(), key=lambda kv: t(kv[1][0]["earliest"])):
        dated = r["earliest"][:10] if r["latest"][:10] == r["earliest"][:10] else f"by {r['latest'][:10]}"
        idx.append(f"| evidence/{name} | {r['source']} {r['kind']} | {dated} |")
    (ask / "index.md").write_text("\n".join(idx) + "\n")
    code = adm["code"]
    (ask / "code.txt").write_text("\n".join(f"{k}: {v}" for k, v in code.items() if k != "all") + "\n")
    (ask / "recordings.txt").write_text("\n".join(f"{rid}: {d['status']}" for rid, d in adm["recordings"].items()) + "\n")
    hits = scan_payload(case_dir)
    if hits:
        shutil.rmtree(ask)
        raise SystemExit("payload refused, key material found:\n" + "\n".join(hits))
    return len(files)


def scan_payload(case_dir):
    """Key phrases not cleared by a 'keep' decision, verbatim key lines, and words only the authoring side uses."""
    key = (case_dir / "key.md").read_text()
    kept = {f["record"] for f in read_json(case_dir / "leaks.json", {"flags": []})["flags"] if f.get("decision") == "keep"}
    sources = read_json(case_dir / "payload_map.json", {})
    # Expected sources name pages that are meant to be in the snapshot, so they are not key material.
    body = "\n".join(section(key, s) for s in ("Cause", "Evidence available at the decision time", "Fix or next step", "Limits", "Acceptable conclusions"))
    lines = [l.strip(" |-*") for l in body.splitlines() if len(l.strip(" |-*")) >= 40]
    hits = []
    flags = read_json(case_dir / "leaks.json", {"flags": []})["flags"]
    question_kept = any(f["record"] == leaks.QUESTION and f.get("decision") == "keep" for f in flags)
    for f in sorted((case_dir / "ask").rglob("*")):
        if not f.is_file():
            continue
        body = f.read_text()
        cleared = question_kept if f.name == "question.md" else bool(kept & set(sources.get(f.name, [])))
        for p in leaks.phrases(key):
            m = re.search(p, body, re.I)
            if m and not cleared:
                hits.append(f"{f.name}: answer phrase /{p}/ ('{m.group(0)}')")
        if not (f.name == "question.md" and question_kept):
            hits += [f"{f.name}: a line of the key appears verbatim" for l in lines if l in body]
        m = FORBIDDEN.search(body)
        if m:
            hits.append(f"{f.name}: '{m.group(0)}' belongs to the authoring side")
    return hits


def manifest(case_dir):
    """Hashes of everything approval covers: the case files, the payload, the bundle as delivered, and the source
    recordings and sidecars the bundle was built from (so replacing one after approval fails verify)."""
    files = [case_dir / n for n in HASHED if (case_dir / n).exists()] + sorted(p for p in (case_dir / "ask").rglob("*") if p.is_file())
    files += sorted(p for p in (case_dir / "bundle").rglob("*") if p.is_file() and p.name != "check.json") if (case_dir / "bundle").exists() else []
    out = {str(p.relative_to(case_dir)): sha256(p) for p in files}
    for rid, s in (read_json(case_dir / "bundle" / "inputs.json", {}) or {}).get("sources", {}).items():
        for kind in ("recording", "sidecar"):
            if s.get(kind):
                out[f"source:{rid}:{kind}"] = sha256(s[kind]) if Path(s[kind]).exists() else "missing"
    return out


def approve(case_dir, by):
    """The final approval: of the payload and the bundle together, as they will be delivered."""
    check = read_json(case_dir / "bundle" / "check.json")
    if not check:
        raise SystemExit(f"build the bundle first, then approve: python3 -m backtest bundle {case_dir} --recordings ...")
    if not check.get("ready_for_approval"):
        raise SystemExit(f"the bundle isn't ready: {check.get('next')}. See {case_dir / 'bundle' / 'check.json'}")
    built = (read_json(case_dir / "bundle" / "inputs.json", {}) or {}).get("payload", {})
    now = {str(p.relative_to(case_dir)): sha256(p) for p in (case_dir / "ask").rglob("*") if p.is_file()}
    if built != now:
        raise SystemExit("the payload changed after the bundle was built: run bundle again, then approve")
    m = manifest(case_dir)
    body = json.dumps(m, sort_keys=True).encode()
    import hashlib
    write_json(case_dir / "manifest.json", dict(files=m, manifest_sha256=hashlib.sha256(body).hexdigest(), approved_by=by,
                                                  approved_at=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")))
    return hashlib.sha256(body).hexdigest()


def verify(case_dir):
    saved = read_json(case_dir / "manifest.json")
    if not saved:
        return ["not approved: no manifest.json"]
    now = manifest(case_dir)
    bad = [f"changed since approval: {n}" for n in saved["files"] if now.get(n) != saved["files"][n]]
    bad += [f"added since approval: {n}" for n in now if n not in saved["files"]]
    return bad


def inventory(case_dir, check, inputs):
    """Add (or replace) the upload inventory in review.md, so the person approving sees what will be delivered."""
    p = case_dir / "review.md"
    body = p.read_text().split("\n## Upload inventory")[0].rstrip() if p.exists() else f"# Review before approving: {case_dir.name}"
    out = ["", "## Upload inventory", ""]
    if check.get("synthetic"):
        out += ["**Synthetic demonstration:** these files are generated fixtures, not a team's recordings.", ""]
    out += [f"- SDK upload: {len(check['sdk_files'])} files, {check['sdk_bytes'] // 1024} KB: " + (", ".join(check["sdk_files"]) or "none"),
            f"- documents.zip: {check['documents_zip_bytes'] // 1024} KB (attach in the same session you ask in; kept 7 days)",
            f"- code: see bundle/code.txt",
            f"- topics dropped: {inputs.get('drop_topics') or 'none'}",
            f"- metadata removed after leak review: {', '.join(inputs.get('excluded_metadata') or []) or 'none'}",
            f"- waived recordings: {', '.join(f'{k} ({v})' for k, v in (inputs.get('waivers') or {}).items()) or 'none'}"]
    out += [f"- {n}" for n in check.get("notes", [])]
    out += [f"- **missing:** {n}" for n in check.get("missing", [])]
    out += ["", f"Ready for approval: **{check.get('ready_for_approval')}**. {check.get('next', '')}"]
    p.write_text(body + "\n" + "\n".join(out) + "\n")


def review(case_dir, records):
    """review.md: one page to read before approving. It sits beside ask/, not in it, because it names what was held
    back and why, which the asking side mustn't see."""
    adm = read_json(case_dir / "admissions.json")
    pmap = read_json(case_dir / "payload_map.json", {})
    by_id = {r["id"]: r for r in records}
    flags = read_json(case_dir / "leaks.json", {"flags": []})["flags"]
    q = (case_dir / "ask" / "question.md").read_text().strip()
    out = [f"# Review before approving: {case_dir.name}", "", "Read this page, then open any file it points to. "
           "It is not part of the payload.", "", "## The question Alloy will get", "", "> " + q.replace("\n", "\n> "), "",
           "## What goes in", "", "| File | Records | Newest record |", "| --- | --- | --- |"]
    for name, ids in sorted(pmap.items()):
        newest = max((by_id[i] for i in ids if i in by_id), key=order, default=None)
        out.append(f"| evidence/{name} | {len(ids)} | {newest['latest'][:16] if newest else '?'} |")
    groups = collections.defaultdict(list)
    for rid, d in adm["records"].items():
        if d["status"] != "admitted":
            groups[d["status"]].append((rid, d))
    out += ["", f"## Left out: {sum(len(v) for v in groups.values())} records", ""]
    out.append("Check the held ones: if you knew one before the decision time, correct its time and run the cutoff again.")
    for status in ("held", "superseded", "excluded"):
        rows = groups.get(status, [])
        if not rows:
            continue
        out += ["", f"**{status.capitalize()}** ({len(rows)})", ""]
        shown = rows if status == "held" else rows[:10]
        out += [f"- {d.get('ref') or rid}: {d['title'][:70]} ({d['reason'][:120]})" for rid, d in shown]
        if len(rows) > len(shown):
            out.append(f"- and {len(rows) - len(shown)} more, all in admissions.json")
    out += ["", "## Leak decisions", ""]
    if flags:
        out += ["| Record | Why flagged | Decision | Note | Context |", "| --- | --- | --- | --- | --- |"]
        out += [f"| {f['record']} | {f['why']} | {f.get('decision')} | {f.get('note', '')} | {f['context'][:100]} |" for f in flags]
    else:
        out.append("No flags.")
    out += ["", "## Recordings and code", ""]
    out += [f"- {rid}: {d['status']} ({d['reason']})" for rid, d in adm["recordings"].items()] or ["- none"]
    out += [f"- code: {k}: {v}" for k, v in adm["code"].items() if k != "all"]
    (case_dir / "review.md").write_text("\n".join(out) + "\n")
