#!/usr/bin/env python3
"""Mouth tracking and per-frame mouth activity for generated takes (numpy + ffmpeg + Pillow, local).

A face box is tracked through the whole source file (normalised cross-correlation, frame to frame, forward and
backward from a reference frame); the mouth box rides on the face box. Per source frame we store:
  open  — fraction of dark pixels in the mouth box (an open mouth shows a dark cavity), threshold adaptive per take
  move  — mean absolute change of the mouth box versus the previous frame (articulation), face motion removed
Results are cached in $LIPS_CACHE (default ~/.cache/tsrct-lips)/<source>-<char>-<hash>.npz (keyed on path, mtime, ROI).

  lips.py track <source.mp4> <char> --t REF --face x,y,w,h --mouth dx,dy,w,h     # mouth is relative to the face box
  lips.py strip <source.mp4> <char> --t REF --face ... --mouth ... --from A --to B --out strip.jpg
               [--env voice.wav --at T]   # yellow bar: voice loudness, read from T s into voice.wav, one per frame
"""
import argparse, hashlib, io, json, os, subprocess, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from _font import label_font

CACHE = Path(os.environ.get("LIPS_CACHE", Path.home() / ".cache/tsrct-lips"))
FONT = label_font(14)
SC = 0.5   # analysis scale


def probe(src):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                   "stream=width,height,r_frame_rate,nb_frames", "-of", "json", str(src)])
    s = json.loads(out)["streams"][0]
    n, d = map(int, s["r_frame_rate"].split("/"))
    return s["width"], s["height"], n / d


def frames(src, scale=SC, gray=True):
    W, H, fps = probe(src)
    w, h = int(W * scale) // 2 * 2, int(H * scale) // 2 * 2
    fmt, ch = ("gray", 1) if gray else ("rgb24", 3)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(src), "-vf", f"scale={w}:{h}:flags=area",
                          "-f", "rawvideo", "-pix_fmt", fmt, "-"], capture_output=True).stdout
    a = np.frombuffer(raw, np.uint8)
    a = a.reshape(-1, h, w) if gray else a.reshape(-1, h, w, 3)
    return a, fps


def ncc_search(img, tpl, cx, cy, r):
    """Best top-left (x, y) of tpl in img within +-r px of (cx, cy) by normalised cross-correlation."""
    th, tw = tpl.shape
    t = tpl.astype(np.float32); t = (t - t.mean()) / (t.std() + 1e-6)
    best = (-2, cx, cy)
    H, W = img.shape
    for y in range(max(0, cy - r), min(H - th, cy + r) + 1, 1):
        for x in range(max(0, cx - r), min(W - tw, cx + r) + 1, 1):
            p = img[y:y + th, x:x + tw].astype(np.float32)
            s = p.std()
            if s < 1e-3: continue
            c = float(((p - p.mean()) / s * t).mean())
            if c > best[0]: best = (c, x, y)
    return best


def ncc_search_fast(img, tpl, cx, cy, r, step=2):
    c, x, y = ncc_search_coarse(img, tpl, cx, cy, r, step)
    return ncc_search(img, tpl, x, y, step)


def ncc_search_coarse(img, tpl, cx, cy, r, step):
    th, tw = tpl.shape
    t = tpl.astype(np.float32); t = (t - t.mean()) / (t.std() + 1e-6)
    best = (-2, cx, cy)
    H, W = img.shape
    for y in range(max(0, cy - r), min(H - th, cy + r) + 1, step):
        for x in range(max(0, cx - r), min(W - tw, cx + r) + 1, step):
            p = img[y:y + th, x:x + tw].astype(np.float32)
            s = p.std()
            if s < 1e-3: continue
            c = float(((p - p.mean()) / s * t).mean())
            if c > best[0]: best = (c, x, y)
    return best


def key(src, char, args):
    h = hashlib.md5(json.dumps([str(Path(src).resolve()), Path(src).stat().st_mtime, char, args]).encode()).hexdigest()[:8]
    return CACHE / f"{Path(src).stem}-{char}-{h}.npz"


def track_keys(src, char, keys, size, refine=6):
    """Mouth centre keyframed by hand ([t, cx, cy] in full-res px), linearly interpolated, then refined locally
    (+-refine px) against the previous frame. For fast, turning heads where whole-face tracking slips."""
    p = key(src, char, [keys, size, refine])
    if p.exists():
        z = np.load(p)
        return {k: z[k] for k in z.files}
    F, fps = frames(src)
    n = len(F)
    w, h = [int(round(v * SC)) for v in size]
    ks = sorted(keys)
    T = np.array([k[0] for k in ks]); X = np.array([k[1] for k in ks]); Y = np.array([k[2] for k in ks])
    pos = np.zeros((n, 2), int); conf = np.ones(n)
    r = int(round(refine * SC))
    for i in range(n):
        t = i / fps
        cx, cy = np.interp(t, T, X) * SC, np.interp(t, T, Y) * SC
        x, y = int(round(cx - w / 2)), int(round(cy - h / 2))
        if i > 0 and r > 0:
            px, py = pos[i - 1]
            c, x2, y2 = ncc_search(F[i], F[i - 1][py:py + h, px:px + w], x, y, r)
            if c > 0.5: x, y, conf[i] = x2, y2, c
        pos[i] = (x, y)
    crops = np.stack([F[i][pos[i][1]:pos[i][1] + h, pos[i][0]:pos[i][0] + w] for i in range(n)]).astype(np.float32)
    i0 = int(round(ks[0][0] * fps))
    thr = 0.42 * np.percentile(crops[min(i0, n - 1)], 90)
    openf = (crops < thr).mean(axis=(1, 2))
    move = np.zeros(n); move[1:] = np.abs(np.diff(crops, axis=0)).mean(axis=(1, 2))
    res = {"pos": pos / SC, "conf": conf, "open": openf, "move": move, "fps": np.array(fps),
           "mouth": np.array([0, 0, size[0], size[1]]), "face": np.array([0, 0, size[0], size[1]])}
    CACHE.mkdir(parents=True, exist_ok=True)
    np.savez(p, **res)
    return res


def track_cfg(src, char, cfg):
    if "keys" in cfg:
        return track_keys(src, char, cfg["keys"], cfg["size"], cfg.get("refine", 6))
    return track(src, char, cfg["t"], cfg["face"], cfg["mouth"])


def track(src, char, t_ref, face, mouth, radius=14):
    """Return dict of per-frame arrays (source frame index order)."""
    p = key(src, char, [t_ref, face, mouth])
    if p.exists():
        z = np.load(p)
        return {k: z[k] for k in z.files}
    F, fps = frames(src)
    n = len(F)
    fx, fy, fw, fh = [int(round(v * SC)) for v in face]
    mdx, mdy, mw, mh = [int(round(v * SC)) for v in mouth]
    i0 = min(n - 1, int(round(t_ref * fps)))
    pos = np.zeros((n, 2), int); conf = np.zeros(n)
    pos[i0] = (fx, fy); conf[i0] = 1
    for rng in (range(i0 + 1, n), range(i0 - 1, -1, -1)):
        prev = i0
        for i in rng:
            px, py = pos[prev]
            tpl = F[prev][py:py + fh, px:px + fw]
            c, x, y = ncc_search_fast(F[i], tpl, px, py, radius)
            # anchor to the reference template too, so slow drift can't accumulate
            c0, x0, y0 = ncc_search(F[i], F[i0][fy:fy + fh, fx:fx + fw], x, y, 2)
            if c0 > 0.6: x, y, c = x0, y0, max(c, c0)
            pos[i] = (x, y); conf[i] = c; prev = i
    # mouth crops at analysis scale
    crops = np.stack([F[i][pos[i][1] + mdy:pos[i][1] + mdy + mh, pos[i][0] + mdx:pos[i][0] + mdx + mw] for i in range(n)]).astype(np.float32)
    ref_bright = np.percentile(crops[i0], 90)
    thr = 0.42 * ref_bright
    openf = (crops < thr).mean(axis=(1, 2))
    move = np.zeros(n)
    move[1:] = np.abs(np.diff(crops, axis=0)).mean(axis=(1, 2))
    res = {"pos": pos / SC, "conf": conf, "open": openf, "move": move, "fps": np.array(fps),
           "mouth": np.array(mouth), "face": np.array(face)}
    CACHE.mkdir(parents=True, exist_ok=True)
    np.savez(p, **res)
    return res


def mouth_box(res, i):
    x, y = res["pos"][i]
    dx, dy, w, h = res["mouth"]
    return int(x + dx), int(y + dy), int(w), int(h)


def envelope(wav, fps, t0, n):
    """RMS (dBFS) of `wav` per video frame starting at t0 seconds, n frames."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(wav), "-ac", "1", "-ar", "48000", "-f", "f32le", "-"],
                         capture_output=True).stdout
    x = np.frombuffer(raw, np.float32)
    out = np.full(n, -90.0)
    hop = 48000 / fps
    for k in range(n):
        a = int((t0 + k / fps) * 48000); b = int(a + hop)
        if 0 <= a < len(x):
            seg = x[a:min(b, len(x))]
            if len(seg): out[k] = 20 * np.log10(np.sqrt((seg ** 2).mean()) + 1e-9)
    return out


def strip(src, res, a, b, out, env=None, label=""):
    """Every source frame in [a, b] s: enlarged mouth crop + open/move bars (+ voice envelope)."""
    full, fps = frames(src, scale=1.0, gray=False)
    i0, i1 = int(round(a * fps)), min(len(full) - 1, int(round(b * fps)))
    tiles = []
    o = res["open"]; mv = res["move"]
    omax = max(1e-3, np.percentile(o, 98)); mmax = max(1e-3, np.percentile(mv, 98))
    for k, i in enumerate(range(i0, i1 + 1)):
        x, y, w, h = mouth_box(res, i)
        pad = int(0.35 * w)
        box = (max(0, x - pad), max(0, y - pad), x + w + pad, y + h + pad)
        im = Image.fromarray(full[i]).crop(box).resize((120, int(120 * (box[3] - box[1]) / (box[2] - box[0]))))
        tile = Image.new("RGB", (120, im.height + 64), "black")
        tile.paste(im, (0, 0))
        d = ImageDraw.Draw(tile)
        d.rectangle([pad * 120 / (box[2] - box[0]), pad * 120 / (box[2] - box[0]),
                     (pad + w) * 120 / (box[2] - box[0]), (pad + h) * 120 / (box[2] - box[0])], outline=(0, 255, 0))
        yb = im.height + 2
        d.rectangle([0, yb, int(118 * min(1, o[i] / omax)), yb + 8], fill=(255, 80, 80))
        d.rectangle([0, yb + 10, int(118 * min(1, mv[i] / mmax)), yb + 18], fill=(80, 160, 255))
        if env is not None and k < len(env):
            e = np.clip((env[k] + 60) / 50, 0, 1)
            d.rectangle([0, yb + 20, int(118 * e), yb + 28], fill=(255, 220, 0))
        d.text((2, yb + 32), f"{i / fps:.3f}s", fill="white", font=FONT)
        if label: d.text((2, yb + 47), label, fill=(200, 200, 200), font=FONT)
        tiles.append(tile)
    cols = 12
    rows = (len(tiles) + cols - 1) // cols
    th = max(t.height for t in tiles)
    sheet = Image.new("RGB", (cols * 122, rows * (th + 2)), (40, 40, 40))
    for k, t in enumerate(tiles):
        sheet.paste(t, ((k % cols) * 122, (k // cols) * (th + 2)))
    sheet.save(out, quality=88)
    return out


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    for name in ("track", "strip"):
        s = sp.add_parser(name)
        s.add_argument("src"); s.add_argument("char")
        s.add_argument("--t", type=float, required=True)
        s.add_argument("--face", required=True); s.add_argument("--mouth", required=True)
        if name == "strip":
            s.add_argument("--from", dest="a", type=float, required=True); s.add_argument("--to", dest="b", type=float, required=True)
            s.add_argument("--out", required=True)
            s.add_argument("--env", help="voice WAV to draw as a loudness bar under each frame")
            s.add_argument("--at", type=float, default=0.0, help="time in the voice WAV that lines up with --from")
    a = ap.parse_args()
    face = [int(v) for v in a.face.split(",")]; mouth = [int(v) for v in a.mouth.split(",")]
    res = track(a.src, a.char, a.t, face, mouth)
    fps = float(res["fps"])
    if a.cmd == "track":
        for i in range(len(res["open"])):
            print(f"{i / fps:6.3f}s  pos={res['pos'][i].astype(int)} conf={res['conf'][i]:.2f} open={res['open'][i]:.3f} move={res['move'][i]:.2f}")
    else:
        n = int(round(a.b * fps)) - int(round(a.a * fps)) + 1
        env = envelope(a.env, fps, a.at, n) if a.env else None
        print(strip(a.src, res, a.a, a.b, a.out, env=env))


if __name__ == "__main__":
    main()
