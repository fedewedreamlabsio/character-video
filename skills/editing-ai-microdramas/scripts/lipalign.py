#!/usr/bin/env python3
"""Suggest per-phrase nudges (whole frames) that line voice energy up with visible mouth opening.

  lipalign.py timing.json rois.json --root <project dir> --hd <dir of rNN.mp4 takes> [--voice-dir Sources/Voice] [--max 3]
  (python) lipalign.search(...) — find the take window (first source frame, speed) whose mouth best follows the voice
For every on-camera phrase: voice RMS per timeline frame (processed voice file) vs mouth openness/motion of the
source frames on screen; Pearson correlation at lags -max..+max. A nudge is suggested only when it clearly beats
lag 0 (Δr >= 0.15 and r >= 0.35) and keeps the speech inside the shot.
"""
import argparse, json, subprocess, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
import lips as L

VOICE_DIR = "Sources/Voice"   # processed voice files <lid>.wav, relative to --root


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("timing"); ap.add_argument("rois")
    ap.add_argument("--root", default="."); ap.add_argument("--max", type=int, default=3)
    ap.add_argument("--hd", required=True, help="directory of the generated takes (<src>.mp4)")
    ap.add_argument("--voice-dir", default=VOICE_DIR)
    a = ap.parse_args()
    HD = Path(a.hd)
    tm = json.load(open(a.timing)); rois = json.load(open(a.rois)); fps = tm.get("fps", 24)
    root = Path(a.root)
    out = {}
    for i, l in enumerate(tm["lines"]):
        if l["mode"] != "on" or l.get("nonverbal"): continue
        sh = [s for s in tm["shots"] if s["start"] <= l["speech_start"] < s["end"]][0]
        cfg = rois.get(sh["src"], {}).get(l["speaker"])
        if not cfg: print(f"{l['text'][:30]:<30} no ROI"); continue
        src = root / sh["src"] if sh["src"].startswith("derived") else HD / f"{sh['src']}.mp4"
        tr = L.track_cfg(src, l["speaker"], cfg)
        sfps = float(tr["fps"])
        # voice per timeline frame over the shot
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(root / a.voice_dir / f"{l['lid']}.wav"), "-ac", "1", "-ar", "48000",
                              "-f", "f32le", "-"], capture_output=True).stdout
        x = np.frombuffer(raw, np.float32)
        f0, f1 = sh["f0"], sh["f1"]
        env = np.zeros(f1 - f0)
        for k in range(f1 - f0):
            t_ms = (f0 + k) * 1000 / fps - l["start"] + l["src_in"]     # ms inside the voice file
            if l["src_in"] <= t_ms < l["src_out"]:
                seg = x[int(t_ms * 48):int((t_ms + 1000 / fps) * 48)]
                env[k] = np.sqrt((seg ** 2).mean()) if len(seg) else 0
        mo = np.zeros(f1 - f0); mv = np.zeros(f1 - f0)
        for k in range(f1 - f0):
            st = (sh["src_in"] + k * 1000 / fps) / 1000
            j = max(0, min(len(tr["open"]) - 1, int(st * sfps + 1e-6)))
            mo[k] = tr["open"][j]; mv[k] = tr["move"][j]
        z = lambda v: (v - v.mean()) / (v.std() + 1e-9)
        sig = z(mo) + 0.5 * z(mv)
        voiced = env > 0
        res = []
        for lag in range(-a.max, a.max + 1):
            e = np.roll(env, lag)
            if lag > 0: e[:lag] = 0
            if lag < 0: e[lag:] = 0
            m = (e > 0) | voiced
            r = np.corrcoef(sig[m], e[m])[0, 1] if m.sum() > 6 and e[m].std() > 0 else 0
            s0 = l["speech_start"] + lag * 1000 / fps; s1 = l["speech_end"] + lag * 1000 / fps
            inside = sh["start"] <= s0 and s1 <= sh["end"] + 1
            res.append((lag, r, inside))
        r0 = [r for lag, r, _ in res if lag == 0][0]
        ok = [(lag, r) for lag, r, ins in res if ins]
        best = max(ok, key=lambda t: t[1]) if ok else (0, r0)
        sug = best[0] if (best[1] - r0 >= 0.15 and best[1] >= 0.35) else 0
        out[str(i)] = sug
        print(f"{l['text'][:34]:<34} on {sh['id'][:22]:<22} r(lag) " + " ".join(f"{lag:+d}:{r:+.2f}{'' if ins else 'x'}" for lag, r, ins in res)
              + f"  -> nudge {sug:+d} f")
    print(json.dumps(out))


if __name__ == "__main__":
    main()


# ---------------------------------------------------------------------------------------------------------
def mouth_signal(tr, src_times):
    sfps = float(tr["fps"])
    idx = [max(0, min(len(tr["open"]) - 1, int(t * sfps + 1e-6))) for t in src_times]
    mo = tr["open"][idx]; mv = tr["move"][idx]
    z = lambda v: (v - v.mean()) / (v.std() + 1e-9)
    return z(mo) + 0.5 * z(mv)


def voice_frames(root, lid, src_in, src_out, n_frames, fps, lead_frames=0, voice_dir=VOICE_DIR):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(Path(root) / voice_dir / f"{lid}.wav"), "-ac", "1", "-ar", "48000",
                          "-f", "f32le", "-"], capture_output=True).stdout
    x = np.frombuffer(raw, np.float32)
    env = []
    for k in range(n_frames):
        t = src_in + (k - lead_frames) * 1000 / fps
        seg = x[int(t * 48):int((t + 1000 / fps) * 48)] if src_in <= t < src_out else []
        env.append(np.sqrt((np.asarray(seg) ** 2).mean()) if len(seg) else 0.0)
    return np.array(env)


def search(take_path, char, cfg, phrases, n_out, k0_range, speeds, fps=24, root=".", voice_dir=VOICE_DIR):
    """phrases: [(lid, src_in, src_out, rel_frame)] — rel_frame = where the slice starts inside the shot (frames).
    Returns [(score, k0, speed, [per-phrase r])] best first. Source time of output frame k = (k0 + k*speed)/24."""
    tr = L.track_cfg(take_path, char, cfg)
    envs = [voice_frames(root, lid, a, b, n_out, fps, rel, voice_dir) for lid, a, b, rel in phrases]
    out = []
    for sp in speeds:
        for k0 in k0_range:
            times = [(k0 + k * sp) / 24 for k in range(n_out)]
            if times[-1] > (len(tr["open"]) - 1) / float(tr["fps"]): continue
            sig = mouth_signal(tr, times)
            rs = []
            for e in envs:
                m = e > 0
                rs.append(np.corrcoef(sig[m], e[m])[0, 1] if m.sum() > 6 else 0)
            w = [max(1, (e > 0).sum()) for e in envs]
            out.append((float(np.average(rs, weights=w)), k0, sp, [round(float(r), 2) for r in rs]))
    return sorted(out, reverse=True)
