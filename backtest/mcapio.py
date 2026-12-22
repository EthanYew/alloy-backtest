"""Trim MCAP recordings to a time and drop topics, with the standard library.

rewrite() reads unchunked files and chunks stored without compression. Most recorders compress chunks
(zstd or lz4), which the standard library can't read: for those, trim() runs the `mcap` CLI's filter
command when it is installed, and otherwise says what to install. Nothing here changes the source file.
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


def records(buf, pos=0, end=None):
    end = len(buf) if end is None else end
    while pos + 9 <= end:
        op, n = buf[pos], struct.unpack_from("<Q", buf, pos + 1)[0]
        yield op, bytes(buf[pos + 9:pos + 9 + n])
        pos += 9 + n


def string(b, off):
    n = struct.unpack_from("<I", b, off)[0]
    return b[off + 4:off + 4 + n].decode(), off + 4 + n


def pack_string(s):
    s = s.encode()
    return struct.pack("<I", len(s)) + s


def record(op, body):
    return bytes([op]) + struct.pack("<Q", len(body)) + body


def statistics(messages, schemas, channels, attachments, metadata, start, end, per_channel):
    counts = b"".join(struct.pack("<HQ", c, n) for c, n in sorted(per_channel.items()))
    return record(STATISTICS, struct.pack("<QHIIIIQQ", messages, schemas, channels, attachments, metadata, 0, start, end)
                  + struct.pack("<I", len(counts)) + counts)


def finish(out, stats):
    out += record(DATA_END, struct.pack("<I", 0))
    summary_start = len(out)
    out += stats
    out += record(FOOTER, struct.pack("<QQI", summary_start, 0, 0))
    out += MAGIC
    return bytes(out)


def rewrite(src, dst, end_ns=None, drop=None):
    """Keep messages logged at or before end_ns, on topics that the regular expression drop doesn't match.
    Returns what was kept and dropped. Raises Unsupported for compressed chunks."""
    buf = Path(src).read_bytes()
    if not buf.startswith(MAGIC):
        raise Unsupported(f"{src}: not an MCAP file")
    out = bytearray(MAGIC)
    seen_schemas, seen_channels, kept = set(), set(), set()
    res = dict(messages=0, dropped_messages=0, dropped_topics=[], attachments=0, metadata=0)
    per_channel, times, original = {}, [], None

    def take(op, body):
        nonlocal original
        if op == HEADER and len(out) == len(MAGIC):
            out.extend(record(op, body))
        elif op == SCHEMA:
            sid = struct.unpack_from("<H", body, 0)[0]
            if sid not in seen_schemas:
                seen_schemas.add(sid)
                out.extend(record(op, body))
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
                out.extend(record(op, body))
        elif op == MESSAGE:
            cid = struct.unpack_from("<H", body, 0)[0]
            log_time = struct.unpack_from("<Q", body, 6)[0]
            if cid in kept and (end_ns is None or log_time <= end_ns):
                out.extend(record(op, body))
                res["messages"] += 1
                per_channel[cid] = per_channel.get(cid, 0) + 1
                times.append(log_time)
            else:
                res["dropped_messages"] += 1
        elif op == CHUNK:
            _start, _end, _size, _crc = struct.unpack_from("<QQQI", body, 0)
            compression, off = string(body, 28)
            if compression:
                raise Unsupported(f"{src}: chunks are compressed with {compression}")
            n = struct.unpack_from("<Q", body, off)[0]
            for op2, body2 in records(body, off + 8, off + 8 + n):
                take(op2, body2)
        elif op == ATTACHMENT:
            if end_ns is None or struct.unpack_from("<Q", body, 0)[0] <= end_ns:
                out.extend(record(op, body))
                res["attachments"] += 1
        elif op == METADATA:
            out.extend(record(op, body))
            res["metadata"] += 1
        elif op == STATISTICS and original is None:
            original = struct.unpack_from("<QQ", body, 26)

    for op, body in records(buf, len(MAGIC), len(buf) - len(MAGIC)):
        if op == FOOTER:
            break
        take(op, body)
    if times:
        start, end = min(times), max(times)
    elif original:
        start, end = original[0], min(original[1], end_ns) if end_ns is not None else original[1]
    else:
        start = end = 0
    stats = statistics(res["messages"], len(seen_schemas), len(kept), res["attachments"], res["metadata"], start, end, per_channel)
    Path(dst).write_bytes(finish(out, stats))
    res.update(start_ns=start, end_ns=end, method="standard library")
    return res


def trim(src, dst, end_ns=None, drop=None):
    """rewrite(), or the mcap CLI for compressed files. Returns what was done, or raises Unsupported with the fix."""
    try:
        return rewrite(src, dst, end_ns, drop)
    except Unsupported as e:
        cli = shutil.which("mcap")
        if not cli:
            raise Unsupported(f"{e}. Install the mcap CLI (github.com/foxglove/mcap/releases) and run bundle again") from e
        cmd = [cli, "filter", str(src), "-o", str(dst)]
        if end_ns is not None:
            cmd += ["--end", str(end_ns)]
        if drop:
            cmd += ["--exclude-topic-regex", drop]
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        return dict(method="mcap CLI: " + " ".join(cmd[1:2] + cmd[4:]))


def write(path, start_ns, messages, topics):
    """A small unchunked MCAP file: one channel per topic (no schema) and messages as (topic, log_time_ns, bytes).
    Used by the demo and the tests."""
    out = bytearray(MAGIC)
    out += record(HEADER, pack_string("") + pack_string("backtest"))
    ids = {t: i + 1 for i, t in enumerate(topics)}
    for t, i in ids.items():
        out += record(CHANNEL, struct.pack("<HH", i, 0) + pack_string(t) + pack_string("json") + struct.pack("<I", 0))
    per = {}
    for seq, (t, when, data) in enumerate(messages):
        out += record(MESSAGE, struct.pack("<HIQQ", ids[t], seq, when, when) + data)
        per[ids[t]] = per.get(ids[t], 0) + 1
    times = [m[1] for m in messages] or [start_ns]
    stats = statistics(len(messages), 0, len(ids), 0, 0, min(times + [start_ns]), max(times), per)
    Path(path).write_bytes(finish(out, stats))
