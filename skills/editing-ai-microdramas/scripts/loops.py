#!/usr/bin/env python3
"""Catalogue the local Apple Loops from their CAF metadata. They install with GarageBand or Logic Pro on a Mac;
check Apple's licence for how you may use them.

  loops.py index                      # -> $LOOPS_INDEX (default ~/.cache/apple-loops/index.json)
  loops.py find [--cat Piano] [--key D] [--type minor] [--desc Cinematic] [--name text] [--bpm 60-90]
"""
import argparse, json, os, shutil, struct, subprocess, sys
from pathlib import Path

# Set APPLE_LOOPS_DIR to read loops copied somewhere else.
ROOT = Path(os.environ.get("APPLE_LOOPS_DIR", "/Library/Audio/Apple Loops"))
IDX = Path(os.environ.get("LOOPS_INDEX", Path.home() / ".cache/apple-loops/index.json"))


def meta(p):
    data = p.read_bytes()
    pos, out = 8, {}
    while pos + 12 <= len(data):
        typ = data[pos:pos + 4]; size = struct.unpack(">q", data[pos + 4:pos + 12])[0]
        if size < 0: break
        body = data[pos + 12:pos + 12 + size]
        if typ == b"uuid" and b"category" in body or typ == b"info":
            parts = body[(16 if typ == b"uuid" else 0) + 4:].split(b"\x00")
            for k, v in zip(parts[0::2], parts[1::2]):
                if k: out[k.decode(errors="ignore")] = v.decode(errors="ignore")
        pos += 12 + size
    return out


def duration(p):
    if shutil.which("afinfo"):  # macOS
        r = subprocess.run(["afinfo", str(p)], capture_output=True, text=True).stdout
        for line in r.splitlines():
            if "estimated duration" in line:
                return float(line.split(":")[1].split()[0])
        return 0.0
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                       capture_output=True, text=True).stdout.strip()
    try:
        return float(r)
    except ValueError:
        return 0.0


def index():
    if not ROOT.is_dir():
        sys.exit(f"No Apple Loops at {ROOT}. They install with GarageBand or Logic Pro on a Mac; "
                 "set APPLE_LOOPS_DIR if they are somewhere else.")
    rows = []
    for p in sorted(ROOT.rglob("*.caf")):
        m = meta(p)
        d = duration(p)
        beats = int(m.get("beat count", "0") or 0)
        rows.append({"name": p.stem, "path": str(p), "dur": round(d, 3), "beats": beats,
                     "bpm": round(60 * beats / d, 2) if beats and d else None,
                     "cat": m.get("category", ""), "key": m.get("key signature", ""), "type": m.get("key type", ""),
                     "sig": m.get("time signature", ""), "desc": m.get("descriptors", ""), "genre": m.get("genre", "")})
    IDX.parent.mkdir(parents=True, exist_ok=True)
    IDX.write_text(json.dumps(rows, indent=0))
    print(f"{len(rows)} loops -> {IDX}")


def by_name():
    """{loop name: row} — builds the index on first use."""
    if not IDX.exists(): index()
    return {r["name"]: r for r in json.loads(IDX.read_text())}


def find(a):
    if not IDX.exists(): index()
    rows = json.loads(IDX.read_text())
    lo, hi = (map(float, a.bpm.split("-")) if a.bpm else (0, 999))
    for r in rows:
        if a.cat and a.cat.lower() not in r["cat"].lower(): continue
        if a.key and r["key"] != a.key: continue
        if a.type and r["type"] != a.type: continue
        if a.desc and not all(d.lower() in r["desc"].lower() for d in a.desc.split(",")): continue
        if a.name and a.name.lower() not in r["name"].lower(): continue
        if r["bpm"] and not (lo <= r["bpm"] <= hi): continue
        print(f'{r["name"]:<38} {r["cat"]:<14} {r["key"]:>2} {r["type"]:<6} {r["bpm"] or 0:6.1f}bpm {r["beats"]:>3}b {r["dur"]:5.1f}s  {r["genre"]:<14} {r["desc"]}')


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("index")
    f = sp.add_parser("find")
    for k in ("cat", "key", "type", "desc", "name", "bpm"): f.add_argument("--" + k)
    a = ap.parse_args()
    index() if a.cmd == "index" else find(a)
