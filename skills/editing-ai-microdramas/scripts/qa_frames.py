#!/usr/bin/env python3
"""Frame-level, multi-layer QA for a finished cut. Free and local (ffmpeg + numpy + Pillow).

Every check runs on every frame (30 fps = 33 ms), not on samples.

  qa_frames.py <video> --timing timing.json --rois rois.json [--dialog dialog.wav --bed bed.wav]
               [--hd <dir of rNN.mp4 takes>] [--root <dir that derived/ paths are relative to>] [--out dir]

Layers (each one writes its own section in <out>/report.md):
  1 TECH     streams, frame count, full decode, loudness, true peak, short-term loudness peaks
  2 PICTURE  per frame: detected cuts vs planned cuts (±1 frame), unplanned cuts/jumps, flashes, black frames,
             frozen runs, duplicate-frame cadence (judder) per shot
  3 TIMING   per shot: motion signature of the output vs the planned source window (is the right moment playing?)
  4 LIPS     per frame: speaker mouth activity vs voice (voice without mouth, mouth without voice, best lag),
             listener mouth stillness under off-camera lines; lip strips (every frame) for visual review
  5 AUDIO    per frame: voice vs bed (music+sfx) level while words play, bed dropouts, clicks at edit points
  6 TEXT     caption reading speed, on-screen time of cards
  7 REVIEW   every-frame contact sheets and ±3-frame strips around every cut for a human/agent look
"""
import argparse, json, re, subprocess, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from _font import label_font

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lips as L  # noqa: E402

FONT = label_font(14)
MOVE_ABS = 8.0   # mean abs change of the mouth box (0-255) per frame; talking p50 10-15, still p90 < 7.5
FONT_S = label_font(11)


def sh(*a):
    return subprocess.run(list(map(str, a)), capture_output=True, text=True)


def gray_frames(video, w=270, h=480):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-vf", f"scale={w}:{h}:flags=area",
                          "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, h, w).astype(np.float32)


def pcm(path, sr=48000):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
                         capture_output=True).stdout
    return np.frombuffer(raw, np.float32)


def per_frame_db(x, fps, n, sr=48000):
    hop = sr / fps
    out = np.full(n, -120.0)
    for k in range(n):
        a, b = int(k * hop), int((k + 1) * hop)
        seg = x[a:b]
        if len(seg): out[k] = 20 * np.log10(np.sqrt(float((seg ** 2).mean())) + 1e-9)
    return out


def runs(mask, min_len=1):
    """[(start, end_exclusive)] of True runs at least min_len long."""
    out, i, n = [], 0, len(mask)
    while i < n:
        if mask[i]:
            j = i
            while j < n and mask[j]: j += 1
            if j - i >= min_len: out.append((i, j))
            i = j
        else:
            i += 1
    return out


class QA:
    def __init__(self, a):
        self.a = a
        self.video = Path(a.video).resolve()
        self.out = Path(a.out) if a.out else self.video.with_suffix(".qa2")
        self.out.mkdir(parents=True, exist_ok=True)
        self.tm = json.load(open(a.timing))
        self.rois = json.load(open(a.rois)) if a.rois else {}
        st = json.loads(sh("ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                           "stream=r_frame_rate,width,height,nb_frames,codec_name", "-of", "json", self.video).stdout)["streams"][0]
        n, d = map(int, st["r_frame_rate"].split("/"))
        self.fps, self.W, self.H, self.codec = n / d, st["width"], st["height"], st["codec_name"]
        self.rep, self.fails, self.warns = [], [], []

    # ---------- helpers ----------
    def t(self, f):
        return f / self.fps

    def tc(self, f):
        return f"{f / self.fps:6.3f}s (f{f})"

    def F(self, ms):
        return int(round(ms / 1000 * self.fps))

    def shot_at(self, f):
        ms = f / self.fps * 1000
        for s in self.tm["shots"]:
            if s["start"] <= ms < s["end"]: return s
        return None

    def src_path(self, src):
        if src is None: return None
        if "/" in src: return Path(self.a.root) / src
        if not self.a.hd: sys.exit(f"shot source {src!r} needs --hd <dir of takes>")
        return Path(self.a.hd) / f"{src}.mp4"

    def fail(self, layer, msg):
        self.fails.append(f"[{layer}] {msg}")

    def warn(self, layer, msg):
        self.warns.append(f"[{layer}] {msg}")

    # ---------- 1 TECH ----------
    def tech(self):
        r = self.rep
        r += ["## 1 TECH", ""]
        nb = int(sh("ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
                    "stream=nb_read_frames", "-of", "csv=p=0", self.video).stdout.strip() or 0)
        dur = float(sh("ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", self.video).stdout)
        dec = sh("ffmpeg", "-v", "error", "-i", self.video, "-f", "null", "-").stderr.strip()
        planned = self.tm["end"] / 1000
        r.append(f"- {self.codec} {self.W}x{self.H} @ {self.fps:g} fps, {nb} frames, {dur:.3f}s (planned {planned:.3f}s)")
        if abs(dur - planned) > 1.5 / self.fps: self.fail("TECH", f"duration {dur:.3f}s vs planned {planned:.3f}s")
        r.append(f"- full decode: {'clean' if not dec else 'ERRORS: ' + dec[:200]}")
        if dec: self.fail("TECH", "decode errors")
        e = sh("ffmpeg", "-nostats", "-i", self.video, "-af", "ebur128=peak=true:metadata=0", "-f", "null", "-").stderr
        I = float(re.findall(r"I:\s+(-?[0-9.]+) LUFS", e)[-1]); TP = float(re.findall(r"Peak:\s+(-?[0-9.]+) dBFS", e)[-1])
        S = [float(x) for x in re.findall(r"S:\s*(-?[0-9.]+)", e) if float(x) > -70]
        M = [float(x) for x in re.findall(r"M:\s*(-?[0-9.]+)", e) if float(x) > -70]
        r.append(f"- loudness {I} LUFS integrated, true peak {TP} dBTP, short-term max {max(S):.1f} LUFS, momentary max {max(M):.1f} LUFS")
        if not -16.5 <= I <= -13.5: self.fail("TECH", f"integrated loudness {I} LUFS outside -15±1.5")
        if TP > -1.0: self.fail("TECH", f"true peak {TP} dBTP > -1")
        if max(S) > I + 7: self.warn("TECH", f"short-term peak {max(S):.1f} LUFS is {max(S) - I:.1f} LU over integrated (a blast?)")
        r.append("")

    # ---------- 2 PICTURE ----------
    def picture(self):
        r = self.rep
        r += ["## 2 PICTURE (every frame)", ""]
        G = gray_frames(self.video)
        self.G = G
        n = len(G)
        self.n = n
        d = np.zeros(n); d[1:] = np.abs(np.diff(G, axis=0)).mean(axis=(1, 2))
        lum = G.mean(axis=(1, 2))
        self.d, self.lum = d, lum
        planned = sorted({self.F(s["start"]) for s in self.tm["shots"] if s["start"] > 0 and not s.get("seamless")})
        for s in self.tm["shots"]:
            if s.get("seamless"): r.append(f"- '{s['id']}' continues the previous shot's action (seamless by design: {s.get('note', '')})")
        events = set()
        for x in self.tm.get("texts", []):
            for k in ("start", "end"):
                if x.get(k) is not None: events.add(self.F(x[k]))
        for k, v in self.tm.get("marks", {}).items(): events.add(self.F(v))
        cuts = []
        for i in range(1, n):
            loc = np.concatenate([d[max(1, i - 6):i], d[i + 1:i + 7]])
            base = np.median(loc) if len(loc) else 0
            if d[i] > 14 and d[i] > 3.5 * max(base, 1.0): cuts.append(i)
        self.cuts = cuts
        r.append(f"- detected cuts: {len(cuts)}; planned cuts: {len(planned)}")
        for p in planned:
            near = [c for c in cuts if abs(c - p) <= 1]
            s = self.shot_at(p)
            if near and near[0] != p and any(abs(p - e) <= 1 for e in events):
                near = [p]     # a graphic entering on the cut moves the biggest frame change by a frame or two
            if not near:
                self.warn("PICTURE", f"planned cut at {self.tc(p)} into '{s['id'] if s else '?'}' not detected (soft/matching cut?)")
            elif near[0] != p:
                self.fail("PICTURE", f"cut into '{s['id']}' lands at f{near[0]}, planned f{p} ({(near[0] - p) * 1000 / self.fps:+.0f} ms)")
        for c in cuts:
            if any(abs(c - p) <= 1 for p in planned): continue
            s = self.shot_at(c)
            if any(-1 <= c - e <= 3 for e in events):
                r.append(f"  - graphic/event change at {self.tc(c)} in '{s['id'] if s else '?'}' (planned event)")
                continue
            self.fail("PICTURE", f"UNPLANNED cut/jump at {self.tc(c)} inside '{s['id'] if s else '?'}' (diff {d[c]:.1f})")
        static = [(self.F(x["start"] * 1000), self.F(x["end"] * 1000)) for x in self.tm.get("static_ok", [])]
        def in_static(f): return any(a <= f < b for a, b in static)
        dup = d < 0.35
        dup[0] = False
        frozen = d < 0.12
        frozen[0] = False
        for a, b in runs(frozen, 3):
            if in_static(a): continue
            s = self.shot_at(a)
            self.fail("PICTURE", f"frozen run (duplicate frames) {self.tc(a)}–{self.tc(b)} ({(b - a) * 1000 / self.fps:.0f} ms) in '{s['id'] if s else '?'}'")
        for a, b in runs(dup & ~frozen, 4):
            if in_static(a): continue
            s = self.shot_at(a)
            self.warn("PICTURE", f"near-still {self.tc(a)}–{self.tc(b)} ({(b - a) * 1000 / self.fps:.0f} ms) in '{s['id'] if s else '?'}' — check it reads as a held moment, not a stall")
        r += ["", "| shot | frames | dup frames | dup cadence | mean motion | verdict |", "|---|---|---|---|---|---|"]
        self.shot_dups = {}
        for s in self.tm["shots"]:
            a, b = self.F(s["start"]), self.F(s["end"])
            idx = [i for i in range(a + 1, min(b, n)) if dup[i]]
            frac = len(idx) / max(1, b - a - 1)
            gaps = np.diff(idx) if len(idx) > 2 else []
            cad = f"every {np.median(gaps):.0f}" if len(gaps) else "-"
            v = "ok"
            if s.get("src") and str(s["src"]).endswith(".png"):
                v = "still (freeze device)"
            elif 0.12 < frac < 0.35 and len(gaps) and np.std(gaps) < 1.2:
                v = "JUDDER (regular duplicate frames: frame-rate conversion)"
                self.warn("PICTURE", f"'{s['id']}' repeats every {np.median(gaps):.0f}th frame ({frac:.0%}) — 24→30 fps judder")
            elif frac >= 0.35 and not in_static(a + 1):
                v = "MOSTLY STATIC"
                self.warn("PICTURE", f"'{s['id']}' has {frac:.0%} duplicate frames")
            self.shot_dups[s["id"]] = frac
            r.append(f"| {s['id']} | {b - a} | {len(idx)} ({frac:.0%}) | {cad} | {d[a + 1:b].mean() if b > a + 1 else 0:.2f} | {v} |")
        jumps = np.where(np.abs(np.diff(lum)) > 40)[0] + 1
        for j in jumps:
            if any(abs(j - c) <= 1 for c in cuts): continue
            self.warn("PICTURE", f"luminance jump {lum[j - 1]:.0f}→{lum[j]:.0f} at {self.tc(j)} (flash?)")
        for a, b in runs(lum < 10, 2):
            self.fail("PICTURE", f"black frames {self.tc(a)}–{self.tc(b)}")
        r.append("")

    # ---------- 3 TIMING ----------
    def timing(self):
        """Uncropped shots: find, for every other output frame, the source frame it actually shows (pixel match
        within +-6 source frames of the plan). Quantisation alone gives 0..-1 source frame (floor sampling)."""
        r = self.rep
        r += ["## 3 TIMING (which source frame is actually on screen, pixel-matched)", ""]
        r += ["| shot | source | frames checked | median Δ | worst Δ | verdict |", "|---|---|---|---|---|---|"]
        G = gray_frames(self.video, 135, 240)
        for s in self.tm["shots"]:
            p = self.src_path(s.get("src"))
            if not p or p.suffix != ".mp4" or not p.exists(): continue
            if s.get("crop"):
                r.append(f"| {s['id']} | {s['src']} | – | – | – | not measured (crop/zoom) |")
                continue
            S = gray_frames(p, 135, 240)
            sfps = float(L.probe(p)[2])
            a, b = self.F(s["start"]), min(self.F(s["end"]), len(G))
            deltas = []
            for f in range(a + 1, b - 1, 2):
                st = (s["src_in"] + (f - a) * 1000 / self.fps) / 1000
                c = int(round(st * sfps))
                cand = range(max(0, c - 6), min(len(S), c + 7))
                errs = [np.abs(G[f] - S[i]).mean() for i in cand]
                i = list(cand)[int(np.argmin(errs))]
                deltas.append((i / sfps - st) * 1000)
            if not deltas: continue
            med, worst = float(np.median(deltas)), float(max(deltas, key=abs))
            tol = 1000 / sfps + 4
            ok = -tol <= med <= 10 and abs(worst) <= tol + 1000 / sfps
            if not ok: self.fail("TIMING", f"'{s['id']}' shows source frames {med:+.0f} ms (worst {worst:+.0f}) from plan")
            r.append(f"| {s['id']} | {s['src']} {s['src_in']}–{s.get('src_out', s['src_in'] + s['end'] - s['start'])} ms | {len(deltas)} | {med:+.0f} ms | {worst:+.0f} ms | {'ok (frame quantisation)' if ok else 'OFF'} |")
        r.append("")

    # ---------- 4 LIPS ----------
    def mouth_series(self, s, char):
        """Per output frame of shot s: (open, move, src_frame_index, track) for character `char`, or None."""
        src = s.get("src")
        cfg = self.rois.get(src, {}).get(char)
        p = self.src_path(src)
        if not cfg or not p or not p.exists(): return None
        tr = L.track_cfg(p, char, cfg)
        sfps = float(tr["fps"])
        a, b = self.F(s["start"]), self.F(s["end"])
        rows = []
        for f in range(a, b):
            st = (s["src_in"] + (f - a) * 1000 / self.fps) / 1000
            i = max(0, min(len(tr["open"]) - 1, int(round(st * sfps))))
            rows.append((f, tr["open"][i], tr["move"][i], i))
        return rows, tr, p

    def lips(self, dialog_db):
        r = self.rep
        r += ["## 4 LIPS (every frame: mouth activity vs voice)", "",
              "voiced = dialogue stem within 22 dB of the line's peak; mouth active = articulation motion above the take's "
              "rest level or the mouth visibly open. Runs are listed when ≥ 5 frames (167 ms).", ""]
        r += ["| line | mode | shot | voiced frames | mouth active while voiced | longest voice-without-mouth | corr open↔voice (best lag) | verdict |",
              "|---|---|---|---|---|---|---|---|"]
        strips = self.out / "lips"; strips.mkdir(exist_ok=True)
        for k, ln in enumerate(self.tm["lines"]):
            if ln.get("nonverbal"):
                r.append(f"| {ln['text'][:34]} | sound | – | – | – | – | – | nonverbal (a kiss, a laugh): judged on the review sheets |")
                continue
            a, b = self.F(ln.get("speech_start", ln["start"])), self.F(ln.get("speech_end", ln["end"]))
            env = dialog_db[a:b]
            if not len(env): continue
            voiced = env > env.max() - 22
            mode = ln.get("mode", "on")
            shots = [s for s in self.tm["shots"] if self.F(s["start"]) < b and self.F(s["end"]) > a]
            for s in shots:
                char = ln["speaker"] if mode == "on" else None
                if mode == "off":
                    cands = [c for c in self.rois.get(s.get("src"), {}) if c != ln["speaker"]]
                    char = cands[0] if cands else None
                if not char:
                    r.append(f"| {ln['text'][:34]} | {mode} | {s['id'][:26]} | – | – | – | – | no face to check |")
                    continue
                ms = self.mouth_series(s, char)
                if not ms:
                    r.append(f"| {ln['text'][:34]} | {mode} | {s['id'][:26]} | – | – | – | – | no ROI for {char} |")
                    self.warn("LIPS", f"no mouth ROI for {char} in {s.get('src')}")
                    continue
                rows, tr, p = ms
                rows = [x for x in rows if a <= x[0] < b]
                if not rows: continue
                o = np.array([x[1] for x in rows]); mv = np.array([x[2] for x in rows])
                rest_mv = np.percentile(tr["move"], 25); hi_mv = np.percentile(tr["move"], 90)
                rest_o = np.percentile(tr["open"], 15); hi_o = np.percentile(tr["open"], 95)
                active = (mv > max(MOVE_ABS, rest_mv + 0.35 * (hi_mv - rest_mv))) | ((o > rest_o + 0.45 * (hi_o - rest_o)) & (o - rest_o > 0.05))
                # mouth activity counts if present within ±1 frame (motion is measured between frames)
                act = active.copy(); act[1:] |= active[:-1]; act[:-1] |= active[1:]
                vv = voiced[[x[0] - a for x in rows]]
                nv = int(vv.sum())
                cov = float((act & vv).sum() / nv) if nv else 1.0
                worst = max([e - s_ for s_, e in runs(vv & ~act)], default=0)
                ev = env[[x[0] - a for x in rows]]
                best = (0, 0)
                if o.std() > 1e-4 and ev.std() > 1e-3 and len(o) > 10:
                    for lag in range(-4, 5):
                        x = o[max(0, lag):len(o) + min(0, lag)]; y = ev[max(0, -lag):len(ev) + min(0, -lag)]
                        if len(x) > 8:
                            c = np.corrcoef(x, y)[0, 1]
                            if c > best[0]: best = (c, lag)
                if mode == "on":
                    verdict = "PASS"
                    if cov < 0.6 or worst >= 8:
                        verdict = "FAIL voice without mouth"
                        self.fail("LIPS", f"'{ln['text'][:40]}' on {s['id']}: mouth active on {cov:.0%} of voiced frames, "
                                          f"longest voice-without-mouth run {worst} frames ({worst * 1000 / self.fps:.0f} ms)")
                    elif cov < 0.8 or worst >= 5:
                        verdict = "WARN weak"
                        self.warn("LIPS", f"'{ln['text'][:40]}' on {s['id']}: mouth active on {cov:.0%} of voiced frames, longest gap {worst} frames")
                else:
                    still_ok = mv <= MOVE_ABS
                    la = ~still_ok.copy(); la[1:] &= ~still_ok[:-1]   # two consecutive moving frames = movement
                    lis = float((la & vv).sum() / nv) if nv else 0
                    verdict = "PASS listener still" if lis < 0.25 else "FAIL listener mouth moves"
                    if lis >= 0.25:
                        self.fail("LIPS", f"off-camera '{ln['text'][:40]}' over {s['id']}: listener {char}'s mouth active on {lis:.0%} of voiced frames")
                    cov = lis
                r.append(f"| {ln['text'][:34]} | {mode} | {s['id'][:26]} | {nv} | {cov:.0%} | {worst} f | {best[0]:+.2f} ({best[1]:+d} f) | {verdict} |")
                # lip strip: every output frame of this line on this shot
                self.lip_strip(rows, tr, p, env, a, strips / f"line{k + 1:02d}-{re.sub('[^a-z]+', '-', s['id'].lower())[:20]}.jpg",
                               f"{ln['speaker']} {mode}: {ln['text'][:40]}", vv, act)
        # mouth moving with no voice, on talking shots
        r += ["", "Mouth moving without any voice (talking shots, ≥ 9 frames = 300 ms):", ""]
        for s in self.tm["shots"]:
            for char in s.get("talking", []):
                ms = self.mouth_series(s, char)
                if not ms: continue
                rows, tr, p = ms
                rest_mv = np.percentile(tr["move"], 25); hi_mv = np.percentile(tr["move"], 90)
                f0 = rows[0][0]
                mv = np.array([x[2] for x in rows])
                act = mv > max(MOVE_ABS, rest_mv + 0.45 * (hi_mv - rest_mv))
                env = dialog_db[f0:f0 + len(rows)]
                silent = env < -45
                for a_, b_ in runs(act & silent, 9):
                    msg = f"{char} talks with no voice {self.tc(f0 + a_)}–{self.tc(f0 + b_)} ({(b_ - a_) * 1000 / self.fps:.0f} ms) on '{s['id']}'"
                    r.append(f"- {msg}")
                    (self.fail if b_ - a_ >= 15 else self.warn)("LIPS", msg)
        r.append("")

    def lip_strip(self, rows, tr, p, env, a, out, label, vv, act):
        full, sfps = L.frames(p, scale=1.0, gray=False)
        tiles = []
        o = tr["open"]; mvv = tr["move"]
        omax = max(1e-3, np.percentile(o, 98)); mmax = max(1e-3, np.percentile(mvv, 98))
        for j, (f, _, _, i) in enumerate(rows):
            x, y, w, h = L.mouth_box(tr, i)
            pad = int(0.35 * w)
            box = (max(0, x - pad), max(0, y - pad), x + w + pad, y + h + pad)
            sc = 110 / (box[2] - box[0])
            im = Image.fromarray(full[i]).crop(box).resize((110, int((box[3] - box[1]) * sc)))
            tile = Image.new("RGB", (110, im.height + 50), "black"); tile.paste(im, (0, 0))
            dd = ImageDraw.Draw(tile)
            yb = im.height + 2
            dd.rectangle([0, yb, int(108 * min(1, o[i] / omax)), yb + 6], fill=(255, 80, 80))
            dd.rectangle([0, yb + 8, int(108 * min(1, mvv[i] / mmax)), yb + 14], fill=(80, 160, 255))
            e = np.clip((env[f - a] + 60) / 50, 0, 1) if 0 <= f - a < len(env) else 0
            dd.rectangle([0, yb + 16, int(108 * e), yb + 22], fill=(255, 220, 0))
            flag = (vv[j] and not act[j])
            dd.text((2, yb + 25), f"{f / self.fps:.3f}", fill=(255, 90, 90) if flag else "white", font=FONT_S)
            dd.text((2, yb + 37), f"f{f}", fill=(180, 180, 180), font=FONT_S)
            if flag: dd.rectangle([0, 0, 109, im.height - 1], outline=(255, 0, 0), width=2)
            tiles.append(tile)
        cols = 15
        th = max(t.height for t in tiles)
        sheet = Image.new("RGB", (cols * 112, ((len(tiles) + cols - 1) // cols) * (th + 2) + 22), (30, 30, 30))
        ImageDraw.Draw(sheet).text((4, 3), label + "   red=open  blue=move  yellow=voice  red frame=voice without mouth",
                                   fill="white", font=FONT)
        for j, t in enumerate(tiles):
            sheet.paste(t, ((j % cols) * 112, 22 + (j // cols) * (th + 2)))
        sheet.save(out, quality=88)

    # ---------- 5 AUDIO ----------
    def audio(self, dialog, bed, dialog_db, bed_db):
        r = self.rep
        r += ["## 5 AUDIO (every frame)", ""]
        r += ["| line | voiced frames | min voice−bed | median voice−bed | frames < +6 dB | verdict |", "|---|---|---|---|---|---|"]
        for ln in self.tm["lines"]:
            a, b = self.F(ln["start"]), self.F(ln["end"])
            v = dialog_db[a:b]; m = bed_db[a:b]
            if not len(v): continue
            vo = v > v.max() - 15
            snr = (v - m)[vo]
            low = int((snr < 6).sum())
            ok = ln.get("nonverbal") or low <= 2
            if not ok: (self.fail if (snr < 3).sum() > 2 else self.warn)("AUDIO", f"'{ln['text'][:40]}': {low} voiced frames with voice < 6 dB over the bed")
            r.append(f"| {ln['text'][:40]} | {int(vo.sum())} | {snr.min():+.1f} dB | {np.median(snr):+.1f} dB | {low} | {'PASS' if ok else 'LOW'} |")
        sil = [(self.F(x["start"] * 1000), self.F(x["end"] * 1000)) for x in self.tm.get("silence_ok", [])]
        for a_, b_ in runs(bed_db < -55, 5):
            if any(a_ >= x - 2 and b_ <= y + 2 for x, y in sil): continue
            self.warn("AUDIO", f"bed (music+sfx) drops out {self.tc(a_)}–{self.tc(b_)}")
            r.append(f"- bed dropout {self.tc(a_)}–{self.tc(b_)}")
        # clicks: sample jumps far above the local level, near edit points
        def dialog_db_at(t):
            f = int(t * self.fps)
            return dialog_db[f] if 0 <= f < len(dialog_db) else -120
        mix = pcm(self.video)
        dx = np.abs(np.diff(mix))
        win = 480
        edges = sorted({self.F(s["start"]) for s in self.tm["shots"]} |
                       {self.F(l["start"]) for l in self.tm["lines"]} | {self.F(l["end"]) for l in self.tm["lines"]})
        clicks = []
        for f in edges:
            c = int(f / self.fps * 48000)
            seg = dx[max(0, c - 2400):c + 2400]
            if len(seg) < win: continue
            loc = np.convolve(seg, np.ones(win) / win, mode="same")
            k = np.argmax(seg / (loc + 1e-4))
            if seg[k] > 0.08 and seg[k] / (loc[k] + 1e-4) > 12:
                clicks.append((max(0, c - 2400) + k) / 48000)
        onsets = [l["speech_start"] / 1000 for l in self.tm["lines"]] + [l["start"] / 1000 for l in self.tm["lines"]]
        natural = [t for t in clicks if any(abs(t - o) < 0.05 for o in onsets) or dialog_db_at(t) > -30]
        clicks = [t for t in clicks if t not in natural]
        for t in clicks:
            self.warn("AUDIO", f"possible click at {t:.3f}s")
        if natural: r.append(f"- transients on voice onsets/inside words (natural, not clicks): " + ", ".join(f"{t:.3f}s" for t in natural))
        r.append(f"- click scan at {len(edges)} edit points: {len(clicks)} candidate(s) " + ", ".join(f"{t:.3f}s" for t in clicks))
        r.append("")

    # ---------- 5b ASSET: is the rendered bed the score file we think it is? ----------
    def asset_check(self, bed, score):
        r = self.rep
        r += ["## 5b ASSET (rendered bed vs the current score file, 1 s windows)", ""]
        # align first: the AAC encoder adds a fixed delay (~20-45 ms) that kills sample-level correlation
        seg = 48000 * 8
        A = np.fft.rfft(bed[:seg], 2 * seg); B = np.fft.rfft(score[:seg], 2 * seg)
        xc = np.fft.irfft(A * np.conj(B))
        cand = np.r_[xc[:4800], xc[-4800:]]
        k = int(np.argmax(cand)); lag = k if k < 4800 else k - 9600
        if lag > 0: bed = bed[lag:]
        elif lag < 0: score = score[-lag:]
        r.append(f"- encoder/render offset {lag / 48:.1f} ms (compensated)")
        n = min(len(bed), len(score)) // 48000
        cs = []
        for k in range(n):
            a, b = bed[k * 48000:(k + 1) * 48000], score[k * 48000:(k + 1) * 48000]
            if np.sqrt((b ** 2).mean()) < 1e-3: cs.append(None); continue
            cs.append(float(np.corrcoef(a, b)[0, 1]))
        vals = [c for c in cs if c is not None]
        med = float(np.median(vals)) if vals else 0
        r.append("- per-second correlation: " + " ".join("–" if c is None else f"{c:.2f}" for c in cs))
        r.append(f"- median {med:.2f} (sfx and ducking lower single windows; a stale or wrong score file gives ~0)")
        if med < 0.6: self.fail("ASSET", f"rendered bed does not match the score file (median r={med:.2f}) — stale packaged asset?")
        r.append("")

    # ---------- 6 TEXT ----------
    def text(self):
        r = self.rep
        r += ["## 6 TEXT", "", "| caption | on screen | chars/s | verdict |", "|---|---|---|---|"]
        items = self.tm.get("captions") or [l for l in self.tm["lines"] if not l.get("nonverbal")]
        for ln in items:
            dur = (ln["end"] - ln["start"]) / 1000
            cps = len(ln["text"]) / max(0.01, dur)
            v = "PASS" if cps <= 20 else "FAST"
            if cps > 20: self.warn("TEXT", f"caption '{ln['text'][:40]}' {cps:.0f} chars/s")
            r.append(f"| {ln['text'][:44]} | {dur:.2f}s | {cps:.1f} | {v} |")
        for x in self.tm.get("texts", []):
            if x.get("end") is None: continue
            dur = (x["end"] - x["start"]) / 1000
            if dur < 0.6: self.warn("TEXT", f"card '{x['id']}' only {dur:.2f}s on screen")
            r.append(f"| card {x['id']} | {dur:.2f}s | – | {'SHORT' if dur < 0.6 else 'PASS'} |")
        r.append("")

    # ---------- 7 REVIEW ----------
    def review(self):
        r = self.rep
        r += ["## 7 REVIEW sheets", ""]
        rv = self.out / "frames"; rv.mkdir(exist_ok=True)
        for old in rv.glob("*.jpg"): old.unlink()
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(self.video), "-vf", "scale=108:192:flags=area",
                              "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
        C = np.frombuffer(raw, np.uint8).reshape(-1, 192, 108, 3)
        per, cols = 60, 15
        cutset = set(self.cuts)
        for s0 in range(0, len(C), per):
            sheet = Image.new("RGB", (cols * 110, (per // cols) * 210), (20, 20, 20))
            dd = ImageDraw.Draw(sheet)
            for j in range(per):
                f = s0 + j
                if f >= len(C): break
                x, y = (j % cols) * 110, (j // cols) * 210
                sheet.paste(Image.fromarray(C[f]), (x + 1, y + 1))
                col = (255, 60, 60) if f in cutset else (230, 230, 230)
                dd.text((x + 2, y + 194), f"{f / self.fps:.2f} f{f}", fill=col, font=FONT_S)
                if f in cutset: dd.rectangle([x, y, x + 109, y + 193], outline=(255, 60, 60), width=2)
            sheet.save(rv / f"frames-{s0 // per:02d}.jpg", quality=85)
        cs = self.out / "cuts"; cs.mkdir(exist_ok=True)
        for old in cs.glob("*.jpg"): old.unlink()
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(self.video), "-vf", "scale=216:384:flags=area",
                              "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
        B = np.frombuffer(raw, np.uint8).reshape(-1, 384, 216, 3)
        for s in self.tm["shots"]:
            p = self.F(s["start"])
            if p == 0: continue
            fr = [f for f in range(p - 3, p + 4) if 0 <= f < len(B)]
            sheet = Image.new("RGB", (len(fr) * 218, 404), (20, 20, 20))
            dd = ImageDraw.Draw(sheet)
            for j, f in enumerate(fr):
                sheet.paste(Image.fromarray(B[f]), (j * 218, 0))
                dd.text((j * 218 + 3, 386), f"{f / self.fps:.3f} f{f}" + (" ◀cut" if f == p else ""), fill="white", font=FONT_S)
            sheet.save(cs / f"cut-f{p:04d}.jpg", quality=85)
        r.append(f"- every frame: {len(list(rv.glob('*.jpg')))} sheets in {rv} (cut frames outlined red)")
        r.append(f"- cut strips (±3 frames): {len(list(cs.glob('*.jpg')))} in {cs}")
        r.append(f"- lip strips (every frame of every line): {self.out / 'lips'}")
        r.append("")

    def run(self):
        self.tech()
        self.picture()
        self.timing()
        dialog_db = bed_db = None
        n = self.n
        if self.a.dialog:
            dialog = pcm(self.a.dialog); dialog_db = per_frame_db(dialog, self.fps, n)
        if self.a.bed:
            bed = pcm(self.a.bed); bed_db = per_frame_db(bed, self.fps, n)
        if dialog_db is not None: self.lips(dialog_db)
        if dialog_db is not None and bed_db is not None: self.audio(dialog, bed, dialog_db, bed_db)
        if self.a.score and self.a.bed: self.asset_check(pcm(self.a.bed), pcm(self.a.score))
        self.text()
        self.review()
        head = [f"# Frame-level QA — {self.video.name}", "",
                f"**{len(self.fails)} FAIL, {len(self.warns)} WARN** · every check runs on all frames at {self.fps:g} fps "
                f"({1000 / self.fps:.1f} ms)", ""]
        head += ["### FAIL"] + [f"- {x}" for x in self.fails] + ["", "### WARN"] + [f"- {x}" for x in self.warns] + [""]
        (self.out / "report.md").write_text("\n".join(head + self.rep))
        print("\n".join(head))
        print(f"report: {self.out / 'report.md'}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video"); ap.add_argument("--timing", required=True); ap.add_argument("--rois")
    ap.add_argument("--dialog"); ap.add_argument("--bed"); ap.add_argument("--out"); ap.add_argument("--score")
    ap.add_argument("--hd", help="directory of the generated takes; shots whose src has no '/' are <hd>/<src>.mp4")
    ap.add_argument("--root", default=".")
    QA(ap.parse_args()).run()


if __name__ == "__main__":
    main()
