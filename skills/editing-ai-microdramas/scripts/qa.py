#!/usr/bin/env python3
"""QA for generated takes and finished cuts. Free and local (ffmpeg + whisper + Pillow).

  qa.py take  <video> [--every 0.25] [--expect "line text" ...]   # one generated take
  qa.py cut   <video> --plan <edit-plan.json> [--every 0.5]          # a finished episode cut

take: labelled contact sheet (time on every frame), word-level transcript of the take's own
      audio compared with the expected line(s), audio level.
cut:  labelled contact sheets, frozen/black/silent spans, loudness + true peak, and a
      line-by-line table: expected line, who should speak, where whisper heard it, what is on screen
      at that moment (from the plan) and whether that is allowed. Writes <video>.qa/report.md.
"""
import argparse, difflib, json, re, shutil, subprocess, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

from _font import label_font

FONT = label_font(22)


def run(*a, **kw):
    return subprocess.run(list(map(str, a)), capture_output=True, text=True, **kw)


def duration(p):
    return float(run("ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p).stdout)


def has_audio(p):
    return "audio" in run("ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", p).stdout


def sheets(video, outdir, every, cols=8, rows=4, tile=(180, 320)):
    outdir.mkdir(parents=True, exist_ok=True)
    fr = outdir / "frames"
    fr.mkdir(exist_ok=True)
    for old in fr.glob("*.png"): old.unlink()
    run("ffmpeg", "-y", "-loglevel", "error", "-i", video, "-vf", f"fps=1/{every},scale={tile[0]}:{tile[1]}", fr / "f%04d.png")
    frames = sorted(fr.glob("f*.png"))
    per = cols * rows
    out = []
    for s in range(0, len(frames), per):
        sheet = Image.new("RGB", (cols * (tile[0] + 4), rows * (tile[1] + 4)), "white")
        for i, f in enumerate(frames[s:s + per]):
            im = Image.open(f).convert("RGB")
            d = ImageDraw.Draw(im)
            t = (s + i) * every + every / 2   # fps filter samples the middle of each interval
            label = f"{t:5.2f}s"
            d.rectangle([0, 0, 92, 28], fill=(0, 0, 0))
            d.text((4, 2), label, fill=(255, 255, 0), font=FONT)
            sheet.paste(im, ((i % cols) * (tile[0] + 4), (i // cols) * (tile[1] + 4)))
        p = outdir / f"sheet{s // per:02d}.jpg"
        sheet.save(p, quality=88)
        out.append(p)
    return out


def transcribe(media, outdir, model="turbo"):
    if not shutil.which("whisper"):
        sys.exit("qa.py needs the whisper command for transcripts: pip install openai-whisper")
    outdir.mkdir(parents=True, exist_ok=True)
    wav = outdir / "audio16k.wav"
    js = outdir / "audio16k.json"
    if not (js.exists() and js.stat().st_mtime > Path(media).stat().st_mtime):   # reuse a fresh transcript
        run("ffmpeg", "-y", "-loglevel", "error", "-i", media, "-vn", "-ac", "1", "-ar", "16000", wav)
        r = run("whisper", wav, "--model", model, "--language", "en", "--word_timestamps", "True",
                "--output_format", "json", "--output_dir", outdir, "--verbose", "False",
                "--condition_on_previous_text", "False")
        if not js.exists():
            sys.exit("whisper failed: " + r.stderr[-500:])
    words = []
    for seg in json.load(open(js))["segments"]:
        for w in seg.get("words", []):
            words.append({"w": w["word"].strip(), "s": w["start"], "e": w["end"], "p": w.get("probability", 1)})
    return words


def norm(t):
    t = t.lower().replace("2019", "twenty nineteen").replace("12", "twelve")
    return re.findall(r"[a-z']+", t)


def find_line(words, text, after=0.0):
    """Best fuzzy match of the line's word sequence in the transcript, starting at/after `after`."""
    target = norm(text)
    if not target: return None
    toks = [(norm(w["w"]), w) for w in words if w["s"] >= after - 0.3]
    flat = [(t, w) for ts, w in toks for t in ts]
    best = None
    n = len(target)
    for i in range(len(flat)):
        for L in (n - 1, n, n + 1):
            if L < 1 or i + L > len(flat): continue
            cand = [t for t, _ in flat[i:i + L]]
            r = difflib.SequenceMatcher(None, cand, target).ratio()
            if not best or r > best[0]:
                best = (r, flat[i][1]["s"], flat[i + L - 1][1]["e"], " ".join(cand))
    return best


def spans(video, kind):
    if kind == "freeze":
        r = run("ffmpeg", "-nostats", "-i", video, "-vf", "freezedetect=n=0.002:d=0.6", "-map", "0:v", "-f", "null", "-")
        st = [float(x) for x in re.findall(r"freeze_start: ([0-9.]+)", r.stderr)]
        du = [float(x) for x in re.findall(r"freeze_duration: ([0-9.]+)", r.stderr)]
    elif kind == "black":
        r = run("ffmpeg", "-nostats", "-i", video, "-vf", "blackdetect=d=0.2:pix_th=0.06", "-an", "-f", "null", "-")
        st = [float(x) for x in re.findall(r"black_start:([0-9.]+)", r.stderr)]
        du = [float(x) for x in re.findall(r"black_duration:([0-9.]+)", r.stderr)]
    else:
        r = run("ffmpeg", "-nostats", "-i", video, "-af", "silencedetect=n=-42dB:d=0.5", "-f", "null", "-")
        st = [float(x) for x in re.findall(r"silence_start: ([0-9.]+)", r.stderr)]
        du = [float(x) for x in re.findall(r"silence_duration: ([0-9.]+)", r.stderr)]
    return list(zip(st, du))


def loudness(video):
    r = run("ffmpeg", "-nostats", "-i", video, "-af", "ebur128=peak=true", "-f", "null", "-")
    i = re.findall(r"I:\s+(-?[0-9.]+) LUFS", r.stderr)
    tp = re.findall(r"Peak:\s+(-?[0-9.]+) dBFS", r.stderr)
    return (float(i[-1]) if i else None, float(tp[-1]) if tp else None)


def cmd_take(a):
    v = Path(a.video).resolve()
    od = v.parent / (v.stem + ".qa")
    sh = sheets(v, od, a.every)
    print(f"sheets: {[str(p) for p in sh]}")
    if not has_audio(v):
        print("audio: none")
        return
    vol = run("ffmpeg", "-nostats", "-i", v, "-af", "volumedetect", "-f", "null", "-").stderr
    print("audio:", " ".join(re.findall(r"(mean_volume: \S+ dB|max_volume: \S+ dB)", vol)))
    words = transcribe(v, od, a.model)
    print("heard:", " ".join(f"{w['w']}@{w['s']:.2f}" for w in words))
    t = 0.0
    for line in a.expect or []:
        m = find_line(words, line, t)
        if m:
            print(f"  expect {line!r}: match {m[0]:.2f} at {m[1]:.2f}-{m[2]:.2f}s  heard {m[3]!r}")
            t = m[2]
        else:
            print(f"  expect {line!r}: NOT FOUND")


def cmd_cut(a):
    v = Path(a.video).resolve()
    od = v.parent / (v.stem + ".qa")
    plan = json.load(open(a.plan))
    rep = [f"# QA report — {v.name}", ""]
    dur = duration(v)
    sh = sheets(v, od, a.every)
    rep.append(f"Duration {dur:.2f}s · contact sheets: " + ", ".join(p.name for p in sh))
    I, TP = loudness(v)
    ok = I is not None and -16.5 <= I <= -13.5 and TP is not None and TP <= -1.0
    rep.append(f"Loudness {I} LUFS, true peak {TP} dBTP → {'PASS' if ok else 'FAIL'} (target −15 ±1.5 LUFS, ≤ −1 dBTP)")
    allowed_static = [(c["start"], c["end"]) for c in plan.get("static_ok", [])]
    def inside(s, d, spans_):
        return any(s >= a_ - 0.05 and s + d <= b_ + 0.05 for a_, b_ in spans_)
    for kind in ("freeze", "black", "silence"):
        found = spans(v, kind)
        bad = [(s, d) for s, d in found if not (kind != "silence" and inside(s, d, allowed_static))
               and not (kind == "silence" and inside(s, d, [(x["start"], x["end"]) for x in plan.get("silence_ok", [])]))]
        rep.append(f"{kind}: {len(bad)} unexpected span(s) " + ", ".join(f"{s:.2f}s+{d:.2f}" for s, d in bad) + (" → FAIL" if bad else " → PASS"))
    words = transcribe(v, od, a.model)
    rep += ["", "| # | speaker | line | planned | heard at | Δ | match | on screen | verdict |", "|---|---|---|---|---|---|---|---|---|"]
    t = 0.0
    fails = 0
    for i, ln in enumerate(plan["lines"]):
        nonverbal = ln.get("nonverbal", False)
        m = None if nonverbal else find_line(words, ln["text"], t)
        good = bool(m and m[0] >= 0.6)
        # Shot overlap is judged on the exact planned placement (verified separately with a dialogue-only
        # export, see PROCESS.md); whisper word starts drift by up to ~0.3 s next to music transients, so
        # whisper only confirms the line is present, in order, and near its slot.
        a0, b0 = ln["start"], ln["start"] + ln.get("dur", 1.0)
        heard = f"{m[1]:.2f}" if good else "—"
        delta = f"{(m[1] - ln['start']):+.2f}" if good else "—"
        if good: t = m[2]
        verdict = []
        if not nonverbal and not good: verdict.append("NOT HEARD")
        elif good and abs(m[1] - ln["start"]) > 0.4: verdict.append("OFF TIMING")
        # judge every shot the spoken line overlaps by more than 0.15 s
        over = [s for s in plan["shots"] if min(b0, s["end"]) - max(a0, s["start"]) > 0.15]
        for shot in over:
            talking = shot.get("talking", [])
            if ln.get("mode", "on") == "on" and ln["speaker"] not in talking:
                verdict.append(f"{shot['id']}: SPEAKER NOT ON SCREEN TALKING")
            others = [c for c in talking if c != ln["speaker"]]
            if others: verdict.append(f"{shot['id']}: WRONG MOUTH ({','.join(others)} talking)")
            if shot.get("still"): verdict.append(f"{shot['id']}: STILL FRAME")
        fails += bool(verdict)
        rep.append(f"| {i+1} | {ln['speaker']} | {ln['text'][:42]} | {ln['start']:.2f} | {heard} | {delta} | "
                   f"{(m[0] if m else 0):.2f} | {', '.join(s['id'] for s in over) or '?'} | "
                   f"{'; '.join(verdict) or 'PASS'} |")
    stills = [s for s in plan["shots"] if s.get("still")]
    rep += ["", f"Story shots built from still images: {len(stills)} ({sum(s['end'] - s['start'] for s in stills):.1f}s) → {'FAIL' if stills else 'PASS'}"]
    music = plan.get("music", [])
    cover = sum(m["end"] - m["start"] for m in music)
    rep.append(f"Music coverage: {cover:.1f}s of {dur:.1f}s → {'PASS' if cover >= 0.8 * dur else 'FAIL'}")
    rep.append(f"Dialogue lines failing: {fails} of {len(plan['lines'])}")
    (od / "report.md").write_text("\n".join(rep))
    print("\n".join(rep))


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    t = sp.add_parser("take"); t.add_argument("video"); t.add_argument("--every", type=float, default=0.25)
    t.add_argument("--expect", nargs="*"); t.add_argument("--model", default="turbo")
    c = sp.add_parser("cut"); c.add_argument("video"); c.add_argument("--plan", required=True)
    c.add_argument("--every", type=float, default=0.5); c.add_argument("--model", default="turbo")
    a = ap.parse_args()
    {"take": cmd_take, "cut": cmd_cut}[a.cmd](a)


if __name__ == "__main__":
    main()
