---
name: editing-ai-microdramas
description: Use when cutting AI-generated character takes (Runway, Seedance, Higgsfield) with dialogue into a short video — microdrama, teaser, ad or story episode — in Tesseract; when lip sync looks off, mouths move without words, music is missing or sounds synthetic, a reviewer says the cut was not checked closely, or there is pressure to generate more shots instead of editing what exists.
---

# Editing AI microdramas

## Overview
Generated mouths flap; they don't say your words. The edit decides which mouth movement each phrase lands on, so
choose dialogue windows by measurement, score with real recordings, and check every frame in layers before anyone
sees the cut. Edit what exists first; propose paid generation only for gaps editing can't close.

The cut is built in Tesseract, a local editor driven from its `tsrct` command line; its own skills cover the
editing mechanics and motion graphics. The QA scripts here read any exported cut. For generating the takes
themselves, see the 3d-previs-to-ai-video skill.

**Requirements:** Python 3 with numpy and Pillow, and ffmpeg/ffprobe on the PATH. `qa.py` also needs the `whisper`
command (`pip install openai-whisper`). `loops.py`, and loop names in `audition.py`, need the Apple Loops that
install with GarageBand or Logic Pro on a Mac (`APPLE_LOOPS_DIR` if they live elsewhere). Set `LABEL_FONT` to
choose the font on contact sheets.

## Workflow (each step ends with its check)
1. **Inventory** every take with `grid.py`: mouth-open/closed windows, usable ranges, character drift. Reject
   images whose physical logic is wrong (a metal ring in a running blender is danger, not metaphor).
   Check: source frames named for every planned shot.
2. **Frame grid:** cut at the takes' 24 fps (reference/tesseract-frame-grid.md). Check: `tsrct export --fps 24`.
3. **Dialogue by the mouth** (reference/lip-sync.md): on camera only while the speaker's mouth moves, off camera
   over a still listener, lines split at pauses, windows chosen with `lipalign`. Check: the build refuses
   wrong-mouth placements; every voice slice has 6 ms fades.
4. **Score from real recordings** (reference/music-from-local-recordings.md). Check: voice 12–20 dB over music.
5. **QA** (reference/frame-qa.md): full mix + dialogue and music stems → `qa_frames.py` 0 FAIL, every WARN
   explained, `qa.py cut` PASS; you have looked at every frame sheet, cut strip and lip strip.
6. **Hand off:** changes, measured numbers, what you could not verify (you cannot listen), 2–4 priced paid
   fixes. Never spend credits without approval.

## Quick reference (scripts/, run with python3)
| Need | Tool |
|---|---|
| Coordinates for crops, ROIs, overlays | `grid.py <video> <t>… --crop x,y,w,h --step 50` |
| Mouth activity per frame, visual strip | `lips.py strip <take> <char> --t … --face … --mouth … --from a --to b` |
| Best take window / per-phrase nudge | `lipalign.search()`; `lipalign.py timing.json rois.json --root . --hd <takes>` |
| Loops by key / tempo / instrument | `loops.py find --cat Strings --type minor --bpm 60-90` |
| "Listen" without ears | `audition.py <file or loop> --out dir` |
| Frame-level QA (7 layers) | `qa_frames.py <video> --timing … --rois … --dialog … --bed … --score … --hd …` |
| Transcript, loudness, per-line table | `qa.py cut <video> --plan plan.json` |

Keep one edit-plan script as the source of truth: it writes `timing.json` (shots in frames, lines placed by their
first sound, sound and text cues as marks), and both the build and the QA read it.

## Common mistakes
| Mistake | Result | Fix |
|---|---|---|
| QA by samples every 0.25–1 s | judder, late cuts, holds, clicks slip through | every frame, every layer |
| 24 fps takes exported at 30 fps | a repeated frame every 4–5 frames | `--fps 24`, frame-grid timing |
| Lip windows picked by eye | mouth closes on stressed syllables (r < 0) | `lipalign` search, then the lip strip |
| Trusting a mouth tracker blindly | readings from the cheek on a turning head | keyframed mouth boxes; strip first |
| Peak-normalising the score | raising one cue lowers everything | cues at RMS references + limiter |
| Re-rendering audio, not re-importing | the project plays the stale copy | content-hashed asset ids; ASSET layer |
| Judging sync on whisper times | ±0.3 s drift near music | onsets on the dialogue-only stem |
| Generation first | credits spent on what editing fixes | edit, then a short priced list |
| Slow-mo clip shorter than planned | minterpolate drops the tail | extra input frames; verify frame count |
