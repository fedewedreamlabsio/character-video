# Tesseract on the frame grid

Verified against renders with the TIMING and PICTURE layers (Tesseract CLI 0.2.0).

## Frame rate
Generated takes are 24 fps. `tsrct export` defaults to 30 fps, which repeats every 4th–5th source frame (judder).
Export with `--fps 24` and plan the whole timeline in frames.

## Timing conventions (24 fps)
- Layer `activeRange` start/end (ms) = `floor(frame * 1000 / 24)`: the layer is on screen from exactly that frame.
- Video `sourceRange` start (ms) = `source_frame * 1000 / 24 + 12`: the renderer shows exactly that source frame
  (TIMING layer reads Δ = −12 ms, i.e. quantisation only).
- Keep a single EDL script as the source of truth (shots in frames, lines placed by their first sound, sfx and text
  cues as marks) that writes timing.json; the build and QA both read it.

## Slow-motion inserts
ffmpeg `minterpolate=fps=24:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1` after
`trim=start_frame=a:end_frame=b+extra,setpts=(PTS-STARTPTS)/speed`, cut to exactly N output frames with
`-frames:v N`. Feed 3–5 extra input frames: minterpolate stops at the last input frame and the clip comes out short.
Verify the frame count (`ffprobe -count_frames`) and record source frames, speed and frame count in a JSON beside the clips.

## Assets are copies
`project import-video` / `import-asset` copy the file into the `.tsrct`. Re-writing the WAV changes nothing in the
project. Import changed audio under a content-hashed id (`x-score2-<md5[:10]>`) and make the build refuse an id that
was not imported (`import_score.py` pattern); the QA ASSET layer catches a stale bed.

## Stems for QA
Build variants that keep picture and drop either voices or music + sfx; commit each into a copy of the project and
export. Mono 48 kHz WAVs of those exports feed the LIPS and AUDIO layers.

## Graphics and text
- Hook words on screen from frame 0 (muted autoplay); captions as word groups timed to the voice, clamped to the
  next caption and to ≤ 2 frames past a cut.
- A slam title: fully opaque on its first frame, scale 110 → 100 % over 0.12 s; check the widest frame stays inside
  the canvas.
- Gradient shades for end cards: `shape(..., fills=[fill(grad("linear", start, end, stops))])`; Rect fills are solid.
- Gotchas: layer ids must be integers (keep readable names); Rect `position` is the top-left corner; font styles
  must match the imported names (e.g. "Black", "Bold"); avoid glyphs the font lacks (♥ pulls in AppleColorEmoji,
  "→" is missing from Georgia); a crop or zoom needs a clamped position so the frame always covers the canvas;
  dim layers belong in the picture stack, under the graphics.
