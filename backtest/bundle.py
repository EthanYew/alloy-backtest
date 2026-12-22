"""Lay one approved case out the way Alloy takes it in, and check it against the SDK's rules.

bundle/
  sdk-upload/        what the storage SDK uploads: recordings and their metadata sidecars
  documents.zip      the approved question and evidence, for a chat attachment
  code.txt           the code revision to pin in a fresh private repo
  check.json         what the local check found

Alloy's documented rules (docs.usealloy.ai, storage SDK uploads and limits, chat):
- the SDK accepts only .mcap, .json and .yaml, and one unsupported file fails the whole upload
- a sidecar describing a recording has 'metadata' in its name
- a chat attachment is at most 250 MB and is kept 7 days
Nothing here uploads anything.
"""
import os
import shutil
import zipfile
from pathlib import Path

from . import package
from .common import read_json, read_jsonl, write_json

SDK_TYPES = {".mcap", ".json", ".yaml"}
CHAT_LIMIT = 250 * 1024 * 1024


def link(src, dst):
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def build(case_dir, recordings_path):
    bad = package.verify(case_dir)
    if bad:
        raise SystemExit("not approved, or changed since approval:\n" + "\n".join(bad))
    adm = read_json(case_dir / "admissions.json")
    by_id = {x["id"]: x for x in read_jsonl(recordings_path)}
    out = case_dir / "bundle"
    if out.exists():
        shutil.rmtree(out)
    sdk = out / "sdk-upload"
    sdk.mkdir(parents=True)
    notes = []
    for rid, d in adm["recordings"].items():
        if d["status"] == "admitted":
            x = by_id[rid]
            link(x["path"], sdk / Path(x["path"]).name)
            if x.get("sidecar"):
                link(x["sidecar"], sdk / Path(x["sidecar"]).name)
        elif d["status"] == "trim":
            notes.append(f"{rid}: runs past the decision time. Trim it first, for example with the mcap CLI "
                         f"(mcap filter --end-secs <decision time>), then add it. Left out of the bundle.")
        else:
            notes.append(f"{rid}: {d['status']}, {d['reason']}")
    with zipfile.ZipFile(out / "documents.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted((case_dir / "ask").rglob("*")):
            if f.is_file() and f.name not in ("code.txt", "recordings.txt"):
                z.write(f, f.relative_to(case_dir / "ask"))
    shutil.copy(case_dir / "ask" / "code.txt", out / "code.txt")
    res = check(out)
    res["notes"] = notes
    write_json(out / "check.json", res)
    return res


def check(out):
    """The SDK refuses a whole upload for one bad file, so check every file before anything is sent."""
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
    return dict(ok=not problems, problems=problems, sdk_files=[p.name for p in sdk],
                sdk_bytes=sum(p.stat().st_size for p in sdk), documents_zip_bytes=z.stat().st_size,
                reminder="Chat attachments are kept 7 days: attach the ZIP in the same session you ask in.")
