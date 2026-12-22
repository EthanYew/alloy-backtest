"""Read, trim and filter MCAP recordings with the standard library, streaming record by record.

rewrite() reads unchunked files and chunks stored without compression. It holds one record (or one chunk) in
memory at a time and writes as it goes, so memory stays bounded by the largest chunk, not the file. Most recorders
compress chunks (zstd or lz4), which the standard library can't read: for those, trim() runs the `mcap` CLI's filter
command when it is installed, and otherwise says what to install. Nothing here changes the source file.

metadata() lists the file's metadata records, which sit outside chunks, so it works on compressed files too.
"""
import re
import shutil
import struct
import subprocess
from pathlib import Path

MAGIC = b"\x89MCAP0\r\n"
HEADER, FOOTER, SCHEMA, CHANNEL, MESSAGE, CHUNK, ATTACHMENT, STATISTICS, METADATA, DATA_END = 1, 2, 3, 4, 5, 6, 9, 11, 12, 15


class Unsupported(Exception):
    pass


def stream(f, end=None):
    """Top-level records from an open file positioned after the magic: (op, body), one at a time."""
    while True:
        head = f.read(9)
        if len(head) < 9:
            return
        op, n = head[0], struct.unpack_from("<Q", head, 1)[0]
        body = f.read(n)
        if len(body) < n:
            return
        yield op, body
        if op == FOOTER:
            return


def records(buf, pos=0, end=None):
    end = len(buf) if end is None else end
    while pos + 9 <= end:
        op, n = buf[pos], struct.unpack_from("<Q", buf, pos + 1)[0]
        yield op, bytes(buf[pos + 9:pos + 9 + n])
        pos += 9 + n


def string(b, off):
    n = struct.unpack_from("<I", b, off)[0]
    return b[off + 4:off + 4 + n].decode(errors="replace"), off + 4 + n


def string_map(b, off):
    n = struct.unpack_from("<I", b, off)[0]
    end, out, off = off + 4 + n, {}, off + 4
    while off < end:
        k, off = string(b, off)
        v, off = string(b, off)
        out[k] = v
    return out, end


def pack_string(s):
    s = s.encode()
    return struct.pack("<I", len(s)) + s


def record(op, body):
    return bytes([op]) + struct.pack("<Q", len(body)) + body


def statistics(messages, schemas, channels, attachments, metadata, start, end, per_channel):
    counts = b"".join(struct.pack("<HQ", c, n) for c, n in sorted(per_channel.items()))
    return record(STATISTICS, struct.pack("<QHIIIIQQ", messages, schemas, channels, attachments, metadata, 0, start, end)
                  + struct.pack("<I", len(counts)) + counts)


def open_mcap(path):
    f = open(path, "rb")
    if f.read(8) != MAGIC:
        f.close()
        raise Unsupported(f"{path}: not an MCAP file")
    return f


def metadata(path):
    """[(name, {key: value})] for every metadata record. These are top-level records, never inside chunks."""
    out = []
    with open_mcap(path) as f:
        for op, body in stream(f):
            if op == METADATA:
                name, off = string(body, 0)
                out.append((name, string_map(body, off)[0]))
    return out


def rewrite(src, dst, end_ns=None, drop=None, drop_metadata=()):
    """Keep messages logged at or before end_ns, on topics that the regular expression drop doesn't match, and leave
    out metadata records named in drop_metadata. Returns what was kept and dropped. Raises Unsupported for
    compressed chunks."""
    res = dict(messages=0, dropped_messages=0, dropped_topics=[], dropped_metadata=[], attachments=0, metadata=0)
    seen_schemas, seen_channels, kept, per_channel = set(), set(), set(), {}
    lo = hi = None
    original = None
    tmp = Path(str(dst) + ".partial")
    with open_mcap(src) as f, open(tmp, "wb") as out:
        out.write(MAGIC)
        written = len(MAGIC)

        def put(op, body):
            nonlocal written
            out.write(record(op, body))
            written += 9 + len(body)

        def take(op, body, top):
            nonlocal original, lo, hi
            if op == HEADER and top and written == len(MAGIC):
                put(op, body)
            elif op == SCHEMA:
                sid = struct.unpack_from("<H", body, 0)[0]
                if sid not in seen_schemas:
                    seen_schemas.add(sid)
                    put(op, body)
            elif op == CHANNEL:
                cid = struct.unpack_from("<H", body, 0)[0]
                if cid in seen_channels:
                    return
                seen_channels.add(cid)
                topic, _ = string(body, 4)
                if drop and re.search(drop, topic):
                    res["dropped_topics"].append(topic)
                else:
                    kept.add(cid)
                    put(op, body)
            elif op == MESSAGE:
                cid = struct.unpack_from("<H", body, 0)[0]
                log_time = struct.unpack_from("<Q", body, 6)[0]
                if cid in kept and (end_ns is None or log_time <= end_ns):
                    put(op, body)
                    res["messages"] += 1
                    per_channel[cid] = per_channel.get(cid, 0) + 1
                    lo = log_time if lo is None else min(lo, log_time)
                    hi = log_time if hi is None else max(hi, log_time)
                else:
                    res["dropped_messages"] += 1
            elif op == CHUNK:
                compression, off = string(body, 28)
                if compression:
                    raise Unsupported(f"{src}: chunks are compressed with {compression}")
                n = struct.unpack_from("<Q", body, off)[0]
                for op2, body2 in records(body, off + 8, off + 8 + n):
                    take(op2, body2, False)
            elif op == ATTACHMENT:
                if end_ns is None or struct.unpack_from("<Q", body, 0)[0] <= end_ns:
                    put(op, body)
                    res["attachments"] += 1
            elif op == METADATA:
                name, _ = string(body, 0)
                if name in drop_metadata:
                    res["dropped_metadata"].append(name)
                else:
                    put(op, body)
                    res["metadata"] += 1
            elif op == STATISTICS and original is None:
                original = struct.unpack_from("<QQ", body, 26)

        try:
            for op, body in stream(f):
                if op == FOOTER:
                    break
                take(op, body, True)
        except Unsupported:
            out.close()
            tmp.unlink(missing_ok=True)
            raise
        if lo is not None:
            start, end = lo, hi
        elif original:
            start, end = original[0], min(original[1], end_ns) if end_ns is not None else original[1]
        else:
            start = end = 0
        put(DATA_END, struct.pack("<I", 0))
        summary_start = written
        out.write(statistics(res["messages"], len(seen_schemas), len(kept), res["attachments"], res["metadata"], start, end, per_channel))
        out.write(record(FOOTER, struct.pack("<QQI", summary_start, 0, 0)))
        out.write(MAGIC)
    tmp.replace(dst)
    res.update(start_ns=start, end_ns=end, method="standard library")
    return res


def trim(src, dst, end_ns=None, drop=None, drop_metadata=()):
    """rewrite(), or the mcap CLI for compressed files. Returns what was done, or raises Unsupported with the fix."""
    try:
        return rewrite(src, dst, end_ns, drop, drop_metadata)
    except Unsupported as e:
        cli = shutil.which("mcap")
        if not cli:
            raise Unsupported(f"{e}. Install the mcap CLI (github.com/foxglove/mcap/releases) and run bundle again") from e
        if drop_metadata:
            raise Unsupported(f"{e}: removing metadata records from a compressed file isn't supported; "
                              "decide those metadata flags 'keep', or export the recording without them") from e
        cmd = [cli, "filter", str(src), "-o", str(dst)]
        if end_ns is not None:
            cmd += ["--end", str(end_ns)]
        if drop:
            cmd += ["--exclude-topic-regex", drop]
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        return dict(method="mcap CLI: " + " ".join(cmd[1:2] + cmd[4:]))


def write(path, start_ns, messages, topics, meta=()):
    """A small unchunked MCAP file: one channel per topic (no schema), messages as (topic, log_time_ns, bytes), and
    metadata records as (name, {key: value}). Used by the demo and the tests."""
    out = bytearray(MAGIC)
    out += record(HEADER, pack_string("") + pack_string("backtest"))
    ids = {t: i + 1 for i, t in enumerate(topics)}
    for t, i in ids.items():
        out += record(CHANNEL, struct.pack("<HH", i, 0) + pack_string(t) + pack_string("json") + struct.pack("<I", 0))
    per = {}
    for seq, (t, when, data) in enumerate(messages):
        out += record(MESSAGE, struct.pack("<HIQQ", ids[t], seq, when, when) + data)
        per[ids[t]] = per.get(ids[t], 0) + 1
    for name, kv in meta:
        pairs = b"".join(pack_string(k) + pack_string(v) for k, v in kv.items())
        out += record(METADATA, pack_string(name) + struct.pack("<I", len(pairs)) + pairs)
    times = [m[1] for m in messages] or [start_ns]
    out += record(DATA_END, struct.pack("<I", 0))
    summary_start = len(out)
    out += statistics(len(messages), 0, len(ids), 0, len(meta), min(times + [start_ns]), max(times), per)
    out += record(FOOTER, struct.pack("<QQI", summary_start, 0, 0))
    out += MAGIC
    Path(path).write_bytes(bytes(out))


def interval_ns(path):
    """(start, end) of messages from the file's statistics record, read from the end of the file."""
    with open(path, "rb") as f:
        f.seek(-(8 + 9 + 20), 2)
        foot = f.read(9 + 20)
        if foot[0] != FOOTER:
            return None
        summary_start = struct.unpack_from("<Q", foot, 9)[0]
        if not summary_start:
            return None
        f.seek(summary_start)
        for op, body in stream(f):
            if op == STATISTICS:
                return struct.unpack_from("<QQ", body, 26)
    return None
