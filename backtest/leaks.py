"""Flag answer-like text in the admitted records for a person to review. It never deletes by itself.

Two kinds of flag:
- a match for one of the key's answer phrases (key.md, '## Answer phrases', one regular expression per bullet)
- resolution-like wording (a RESOLUTION line, a postmortem) in an admitted record from within about two days of the
  incident's first report. Older resolutions are the team's prior knowledge and are not flagged.

Each flag needs a decision in leaks.json before the package can be built:
  "keep"    valid knowledge at the time, such as an older ticket on the same fault
  "exclude" the record gives the answer away; it is left out of the payload

Each new flag comes with a draft decision and its reason. A draft is not a decision: the engineer reads the drafts and
confirms them in one pass (accept_drafts, which records who confirmed), or sets any decision by hand.
"""
import datetime as dt
import re

from .common import bullets, read_json, section, t, write_json

RESOLUTION = re.compile(r"(?i)\bRESOLUTION:|\bpostmortem\b|\broot cause\b")


def phrases(key_md):
    return [p.strip("`") for p in bullets(section(key_md, "Answer phrases"))]


def scan(records, admissions, key_md, reported_day):
    pats = phrases(key_md)
    near = t(f"{reported_day}T00:00:00+00:00") - dt.timedelta(days=2)
    flags = []
    for r in records:
        if admissions["records"].get(r["id"], {}).get("status") != "admitted":
            continue
        text = r["title"] + "\n" + r["text"]
        for p in pats:
            for m in re.finditer(p, text, re.I):
                a, b = max(0, m.start() - 60), min(len(text), m.end() + 60)
                flags.append(dict(record=r["id"], why=f"answer phrase /{p}/", match=m.group(0), context=text[a:b].replace("\n", " ")))
                break
        m = RESOLUTION.search(text)
        if m and t(r["latest"]) >= near:
            a, b = max(0, m.start() - 40), min(len(text), m.end() + 100)
            flags.append(dict(record=r["id"], why="resolution-like text", match=m.group(0), context=text[a:b].replace("\n", " ")))
    return flags


def draft(flag, rec, reported_day):
    """The likely decision, with why. Every flagged record was admitted, so it existed before the decision time;
    the question is whether it is knowledge the team really had then, or a write-up that gives the fix away."""
    if t(rec["latest"]) < t(f"{reported_day}T00:00:00+00:00") - dt.timedelta(days=1):
        return dict(decision="keep", reason="written before the incident was reported: knowledge the team had then")
    if flag["why"] == "resolution-like text":
        return dict(decision="exclude", reason="a write-up from around the incident may describe this fix")
    if rec["earliest"] == rec["latest"]:
        return dict(decision="keep", reason="timestamped before the decision time: the team had this idea then. Exclude it only "
                                            "to test whether Alloy finds the cause without the hint")
    return dict(decision="exclude", reason="names the answer, and its exact time isn't known")


def accept_drafts(case_dir, by, only=None):
    """Turn each undecided flag's draft into its decision, noting who confirmed it. only: 'keep' or 'exclude'."""
    data = read_json(case_dir / "leaks.json", {"flags": []})
    n = 0
    for f in data["flags"]:
        d = f.get("draft")
        if f.get("decision") in ("keep", "exclude") or not d or (only and d["decision"] != only):
            continue
        f.update(decision=d["decision"], note=f"draft confirmed by {by}: {d['reason']}")
        n += 1
    write_json(case_dir / "leaks.json", data)
    return n


def run(case_dir, records):
    adm = read_json(case_dir / "admissions.json")
    if adm is None:
        raise SystemExit(f"no admissions.json in {case_dir}: run the cutoff step first")
    key = (case_dir / "key.md").read_text()
    old = {(f["record"], f["why"]): f for f in read_json(case_dir / "leaks.json", {"flags": []})["flags"]}
    flags = []
    case = read_json(case_dir / "case.json")
    day = case["reported_time"]["value"][:10]
    by_id = {r["id"]: r for r in records}
    for f in scan(records, adm, key, day):
        prev = old.get((f["record"], f["why"]), {})
        f["decision"] = prev.get("decision")
        f["note"] = prev.get("note", "")
        f["draft"] = draft(f, by_id[f["record"]], day)
        flags.append(f)
    write_json(case_dir / "leaks.json", dict(phrases=phrases(key), flags=flags))
    return flags


def undecided(case_dir):
    data = read_json(case_dir / "leaks.json", {"flags": []})
    return [f for f in data["flags"] if f.get("decision") not in ("keep", "exclude")]


def excluded(case_dir):
    data = read_json(case_dir / "leaks.json", {"flags": []})
    return {f["record"] for f in data["flags"] if f.get("decision") == "exclude"}
