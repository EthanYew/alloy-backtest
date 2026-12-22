"""Lay one packaged case out the way Alloy takes it in, and check that it is complete, cut off and clean.

bundle/
  sdk-upload/        what the storage SDK uploads: recordings and their metadata sidecars
  documents.zip      the approved question and evidence, for a chat attachment
  code.txt           the code revision to pin in a fresh private repo
  inputs.json        the source files (with their hashes) and the options this bundle was built from
  check.json         three separate answers: is every file in a format Alloy takes, is the case complete,
                     and is anything in it still waiting for a decision

Alloy's documented rules (docs.usealloy.ai, storage SDK uploads and limits, chat):
- the SDK accepts only .mcap, .json and .yaml, and one unsupported file fails the whole upload
- a sidecar describing a recording has 'metadata' in its name
- a chat attachment is at most 250 MB and is kept 7 days

The bundle is built from the files as they are now, not from what the index said earlier: each recording's real
start and end are read from the file, and one that runs past the decision time is trimmed whatever the index says.
Topics matching --drop-topics are left out of every recording. Sidecar fields and MCAP metadata records are scanned
for key material; a hit becomes a leak flag that needs a decision, and an 'exclude' decision removes that field or
record on the next build. A required recording that can't be delivered makes the case incomplete, unless case.json
waives it with a reason.

The bundle comes before approval: approve hashes the bundle and its source files, so changing a recording or a
sidecar afterwards fails verify. Nothing here uploads anything.
"""
import datetime as dt
import json
import os
import re
import shutil
import zipfile
from pathlib import Path

from . import leaks, mcapio, package
from .common import read_json, read_jsonl, section, sha256, t, write_json

SDK_TYPES = {".mcap", ".json", ".yaml"}
CHAT_LIMIT = 250 * 1024 * 1024


def link(src, dst):
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def key_patterns(case_dir):
    """Answer phrases, and verbatim lines of the key's answer sections, to look for in metadata."""
    key = (case_dir / "key.md").read_text()
    pats = [re.compile(p, re.I) for p in leaks.phrases(key)]
    body = "\n".join(section(key, s) for s in ("Cause", "Evidence available at the decision time", "Fix or next step", "Limits", "Acceptable conclusions"))
    lines = [l.strip(" |-*") for l in body.splitlines() if len(l.strip(" |-*")) >= 40]
    pats += [re.compile(re.escape(l), re.I) for l in lines]
    return pats


def scan_metadata(rec_path, side_path, pats):
    """Leak flags for sidecar fields and MCAP metadata records that match the key."""
    hits = []
    if side_path and Path(side_path).exists():
        for k, v in json.loads(Path(side_path).read_text()).items():
            text = v if isinstance(v, str) else json.dumps(v)
            for p in pats:
                m = p.search(text)
                if m:
                    hits.append(dict(record=f"sidecar:{Path(side_path).name}#{k}", why="key text in a recording's sidecar",
                                     match=m.group(0)[:80], context=f"{k}: {text[:160]}"))
                    break
    try:
        for name, kv in mcapio.metadata(rec_path):
            text = name + " " + " ".join(f"{k}={v}" for k, v in kv.items())
            for p in pats:
                m = p.search(text)
                if m:
                    hits.append(dict(record=f"mcap-metadata:{Path(rec_path).name}#{name}", why="key text in a recording's metadata record",
                                     match=m.group(0)[:80], context=text[:160]))
                    break
    except mcapio.Unsupported as e:
        hits.append(dict(record=f"mcap-metadata:{Path(rec_path).name}", why="metadata couldn't be read", match="", context=str(e)[:160]))
    return hits


def place(x, sdk, end_ns, drop, excluded):
    """Copy a recording and its sidecar into sdk-upload/: trimmed, filtered and stripped of excluded metadata as asked."""
    src = Path(x["path"])
    name = src.name
    drop_meta = {f.split("#", 1)[1] for f in excluded if f.startswith(f"mcap-metadata:{name}#")}
    if end_ns is None and not drop and not drop_meta:
        link(src, sdk / name)
        done = None
    else:
        done = mcapio.trim(src, sdk / name, end_ns, drop, drop_meta)
    if x.get("sidecar"):
        side = Path(x["sidecar"])
        drop_keys = {f.split("#", 1)[1] for f in excluded if f.startswith(f"sidecar:{side.name}#")}
        if done is None and not drop_keys:
            link(side, sdk / side.name)
        else:
            meta = {k: v for k, v in json.loads(side.read_text()).items() if k not in drop_keys}
            meta["backtest"] = dict(trimmed_to_ns=end_ns, dropped_topic_pattern=drop, removed_fields=sorted(drop_keys),
                                    **{k: v for k, v in (done or {}).items() if k != "method"}, method=(done or {}).get("method", "copied"))
            (sdk / side.name).write_text(json.dumps(meta, indent=1))
    return done


def build(case_dir, recordings_path, drop=None):
    case_dir = Path(case_dir)
    if not (case_dir / "ask" / "question.md").exists() or not (case_dir / "payload_map.json").exists():
        raise SystemExit(f"package the case first: python3 -m backtest package {case_dir} --records ...")
    if leaks.undecided(case_dir):
        raise SystemExit(f"{len(leaks.undecided(case_dir))} leak flags still need a decision in {case_dir / 'leaks.json'}")
    case = read_json(case_dir / "case.json")
    adm = read_json(case_dir / "admissions.json")
    by_id = {x["id"]: x for x in read_jsonl(recordings_path)}
    waived = case.get("waivers", {}) or {}
    end_ns = int(t(case["decision_time"]["value"]).timestamp()) * 10**9
    excluded = leaks.excluded(case_dir)
    pats = key_patterns(case_dir)

    out = case_dir / "bundle"
    if out.exists():
        shutil.rmtree(out)
    sdk = out / "sdk-upload"
    sdk.mkdir(parents=True)
    notes, missing, flags, sources = [], [], [], {}
    for rid in case.get("recordings", []):
        d = adm["recordings"].get(rid, dict(status="missing", reason="not in admissions.json: run the cutoff again"))
        if d["status"] == "excluded":
            notes.append(f"{rid}: excluded, {d['reason']}")
            continue
        x = by_id.get(rid)
        problem = None
        if d["status"] in ("missing", "held"):
            problem = f"{rid}: {d['status']}, {d['reason']}"
        elif not x or not x.get("path") or not Path(x["path"]).exists():
            problem = f"{rid}: no file to deliver. Export it to MCAP, index it, and run bundle again"
        if problem:
            (notes if rid in waived else missing).append(problem + (f" (waived: {waived[rid]})" if rid in waived else ""))
            continue
        # The file as it is now, not as it was indexed.
        span = mcapio.interval_ns(x["path"])
        if not span:
            missing.append(f"{rid}: the file has no statistics record, so its times can't be checked")
            continue
        if span[0] > end_ns:
            missing.append(f"{rid}: the file now starts after the decision time; it can't be part of this case")
            continue
        cut = end_ns if span[1] > end_ns else None
        if cut and d["status"] == "admitted":
            notes.append(f"{rid}: the file now runs past the decision time, though it was indexed as ending before it")
        sources[rid] = dict(recording=str(Path(x["path"]).resolve()), recording_sha256=sha256(x["path"]),
                            sidecar=str(Path(x["sidecar"]).resolve()) if x.get("sidecar") else None,
                            sidecar_sha256=sha256(x["sidecar"]) if x.get("sidecar") else None)
        flags += scan_metadata(x["path"], x.get("sidecar"), pats)
        try:
            done = place(x, sdk, cut, drop, excluded)
        except mcapio.Unsupported as e:
            (notes if rid in waived else missing).append(f"{rid}: {e}")
            continue
        if done:
            what = []
            if cut:
                what.append("trimmed to the decision time")
            if done.get("dropped_topics"):
                what.append("dropped " + ", ".join(done["dropped_topics"]))
            if done.get("dropped_metadata"):
                what.append("removed metadata " + ", ".join(done["dropped_metadata"]))
            notes.append(f"{rid}: {'; '.join(what) or 'copied through the filter'} ({done['method']})")

    new = leaks.add_flags(case_dir, flags)
    with zipfile.ZipFile(out / "documents.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted((case_dir / "ask").rglob("*")):
            if f.is_file() and f.name not in ("code.txt", "recordings.txt"):
                z.write(f, f.relative_to(case_dir / "ask"))
    shutil.copy(case_dir / "ask" / "code.txt", out / "code.txt")
    payload = {str(p.relative_to(case_dir)): sha256(p) for p in (case_dir / "ask").rglob("*") if p.is_file()}
    write_json(out / "inputs.json", dict(sources=sources, payload=payload, drop_topics=drop, decision_time=case["decision_time"]["value"],
                                         waivers=waived, excluded_metadata=sorted(f for f in excluded if f.startswith(("sidecar:", "mcap-metadata:")))))
    res = check(out)
    undecided = [f["record"] for f in leaks.undecided(case_dir)]
    res.update(complete=not missing, missing=missing, notes=notes, metadata_flags_added=new,
               undecided_flags=undecided, synthetic=bool(case.get("synthetic")),
               built_at=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"))
    res["ready_for_approval"] = res["ok"] = res["format_ok"] and res["complete"] and not undecided
    if undecided:
        res["next"] = "decide the new metadata flags in leaks.json (exclude removes the field or record), then run bundle again"
    elif not res["complete"]:
        res["next"] = "deliver the missing recordings, or waive each in case.json \"waivers\" with the reason the case still holds without it"
    else:
        res["next"] = "read review.md (it now lists the upload inventory), then approve"
    write_json(out / "check.json", res)
    package.inventory(case_dir, res, read_json(out / "inputs.json"))
    write_json(case_dir / "receipt.template.json", RECEIPT_TEMPLATE)
    return res


# Filled in by whoever asks Alloy, saved as receipt.json beside reply.md. The report calls the handoff unverified
# until every field is filled: it is the only record of what Alloy was actually given.
RECEIPT_TEMPLATE = dict(
    asked_by=None, asked_at=None, surface="chat | mission | MCP hand-off", workspace="the eval workspace's name",
    fresh_context=None, later_sources_visible=None,
    code_access="the pinned commit Alloy could read, and how (private branch, repo)",
    recordings_uploaded=None, documents_attached=None, reply_saved_whole=None,
    conversation_ref="link or id of the Alloy conversation", credits=None,
    manifest_sha256="from manifest.json, after verify passes", notes="")


def check(out):
    """Format only: the SDK refuses a whole upload for one bad file, so check every file before anything is sent."""
    problems = []
    sdk = sorted(p for p in (out / "sdk-upload").iterdir())
    for p in sdk:
        if p.suffix.lower() not in SDK_TYPES:
            problems.append(f"{p.name}: the SDK accepts only .mcap, .json and .yaml")
    mcaps = [p for p in sdk if p.suffix == ".mcap"]
    for m in mcaps:
        if not any(s.name.startswith(m.stem) and "metadata" in s.name for s in sdk if s.suffix == ".json"):
            problems.append(f"{m.name}: no sidecar with 'metadata' in its name")
    for s in sdk:
        if s.suffix == ".json" and "metadata" not in s.name:
            problems.append(f"{s.name}: a JSON file that isn't a metadata sidecar")
    z = out / "documents.zip"
    if z.stat().st_size > CHAT_LIMIT:
        problems.append(f"documents.zip is {z.stat().st_size // 2**20} MB; a chat attachment is at most 250 MB")
    return dict(ok=not problems, format_ok=not problems, problems=problems, sdk_files=[p.name for p in sdk],
                sdk_bytes=sum(p.stat().st_size for p in sdk), documents_zip_bytes=z.stat().st_size,
                reminder="Chat attachments are kept 7 days: attach the ZIP in the same session you ask in.")
