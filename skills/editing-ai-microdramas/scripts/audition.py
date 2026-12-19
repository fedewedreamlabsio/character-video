#!/usr/bin/env python3
"""'Listen' to music files without ears: waveform + log-frequency spectrogram + beat grid + note-level chroma,
estimated key, onset density, loudness. One PNG per file plus a text summary.

  audition.py <file-or-loop-name> [...] --out dir [--bpm N]
Loop names are looked up in the Apple Loops index (loops.py).
"""
import argparse, json, subprocess
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from _font import label_font

FONT = label_font(13)
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import loops  # noqa: E402
NOTES = "C C# D D# E F F# G G# A A# B".split()
MAJ = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MIN = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
SR = 22050


def pcm(p):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(p), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True).stdout
    return np.frombuffer(raw, np.float32)


def stft(x, n=4096, hop=512):
    w = np.hanning(n)
    frames = [x[i:i + n] * w for i in range(0, max(1, len(x) - n), hop)]
    return np.abs(np.fft.rfft(np.array(frames), axis=1)), hop


def analyse(x):
    S, hop = stft(x)
    freqs = np.fft.rfftfreq(4096, 1 / SR)
    # chroma (55 Hz .. 2 kHz)
    sel = (freqs > 55) & (freqs < 2000)
    midi = 69 + 12 * np.log2(freqs[sel] / 440)
    pc = np.round(midi).astype(int) % 12
    chroma = np.zeros((len(S), 12))
    for k in range(12):
        chroma[:, k] = (S[:, sel][:, pc == k] ** 2).sum(axis=1)
    prof = chroma.sum(axis=0); prof /= prof.max() + 1e-9
    best = max(((np.corrcoef(prof, np.roll(P, k))[0, 1], NOTES[k] + (" major" if P is MAJ else " minor")) for k in range(12) for P in (MAJ, MIN)))
    flux = np.maximum(0, np.diff(np.log1p(S), axis=0)).sum(axis=1)
    thr = np.median(flux) + 2.5 * np.std(flux)
    onsets = [i for i in range(1, len(flux) - 1) if flux[i] > thr and flux[i] >= flux[i - 1] and flux[i] >= flux[i + 1]]
    cent = (S * freqs).sum(axis=1) / (S.sum(axis=1) + 1e-9)
    return S, hop, prof, best, onsets, cent, chroma


def render(name, x, out, bpm=None, dur=None):
    S, hop, prof, key, onsets, cent, chroma = analyse(x)
    W, Hs = 1400, 260
    img = Image.new("RGB", (W, 100 + Hs + 130 + 40), (16, 16, 20))
    d = ImageDraw.Draw(img)
    T = len(x) / SR
    # waveform (peak per column)
    cols = np.array_split(np.abs(x), W)
    for i, c in enumerate(cols):
        v = float(c.max()) if len(c) else 0
        d.line([(i, 50 - v * 48), (i, 50 + v * 48)], fill=(120, 200, 255))
    # spectrogram, log frequency 40 Hz..11 kHz
    freqs = np.fft.rfftfreq(4096, 1 / SR)
    logf = np.geomspace(40, 11000, Hs)
    idx = np.searchsorted(freqs, logf).clip(0, len(freqs) - 1)
    spec = 20 * np.log10(S[:, idx] + 1e-6)
    spec = np.clip((spec - spec.max() + 70) / 70, 0, 1)
    tcols = np.linspace(0, len(S) - 1, W).astype(int)
    arr = (spec[tcols].T[::-1] * 255).astype(np.uint8)
    rgb = np.stack([arr, (arr * 0.6).astype(np.uint8), (255 - arr) // 3], axis=2)
    img.paste(Image.fromarray(rgb), (0, 100))
    for f, lab in ((100, "100"), (440, "440"), (1000, "1k"), (4000, "4k")):
        y = 100 + Hs - int(np.searchsorted(logf, f))
        d.line([(0, y), (12, y)], fill="white"); d.text((14, y - 7), lab, fill="white", font=FONT)
    # beat grid
    if bpm:
        b = 60 / bpm
        k = 0
        while k * b < T:
            X = int(k * b / T * W)
            d.line([(X, 0), (X, 100 + Hs)], fill=(255, 255, 0) if k % 4 == 0 else (90, 90, 60))
            k += 1
    for o in onsets:
        X = int(o * hop / SR / T * W)
        d.line([(X, 96), (X, 100)], fill=(255, 80, 80))
    # chroma strip (12 rows) over time
    cy = 100 + Hs + 10
    ch = chroma[tcols] / (chroma[tcols].max(axis=1, keepdims=True) + 1e-9)
    for k in range(12):
        row = (ch[:, k] * 255).astype(np.uint8)
        im = Image.fromarray(np.tile(row, (9, 1)))
        img.paste(Image.merge("RGB", (im, im, Image.new("L", im.size, 40))), (30, cy + (11 - k) * 10))
        d.text((2, cy + (11 - k) * 10 - 3), NOTES[k], fill="white", font=FONT)
    rms = 20 * np.log10(np.sqrt((x ** 2).mean()) + 1e-9)
    info = (f"{name} | {T:.2f}s | est. key {key[1]} (r={key[0]:.2f}) | onsets {len(onsets) / T:.1f}/s | "
            f"rms {rms:.1f} dBFS | centroid {np.median(cent):.0f} Hz" + (f" | {bpm} bpm" if bpm else ""))
    d.text((6, 100 + Hs + 135), info, fill="white", font=FONT)
    img.save(out)
    return info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("items", nargs="+"); ap.add_argument("--out", required=True); ap.add_argument("--bpm", type=float)
    a = ap.parse_args()
    od = Path(a.out); od.mkdir(parents=True, exist_ok=True)
    idx = {}
    for it in a.items:
        # Audio files work anywhere; only loop names need the Apple Loops index (macOS).
        if not Path(it).is_file() and not idx:
            idx = loops.by_name()
        if it in idx:
            r = idx[it]; p = r["path"]; bpm = a.bpm or r["bpm"]
            label = f'{it} [{r["cat"]} {r["key"]} {r["type"]}]'
        else:
            p = it; bpm = a.bpm; label = Path(it).name
        x = pcm(p)
        print(render(label, x, od / (Path(str(it)).stem.replace(" ", "_") + ".png"), bpm))


if __name__ == "__main__":
    main()
