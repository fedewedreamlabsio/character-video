# Frame-level QA

Sampling every 0.25–1 s hides exactly the defects viewers feel: a repeated frame, a cut one frame late, a 150 ms
hold, a click, a mouth that closes on the stressed syllable. `scripts/qa_frames.py` checks every frame in layers;
`scripts/qa.py cut` adds a transcript, loudness and the per-line table. Both are free and local.

## Inputs
- the export, plus **stems**: build variants with only voices (`dialog`) and only music + sfx (`bed`), exported and
  converted to mono WAV (give your build script a variant switch for this).
- `timing.json`: `fps`, `end`, `shots[]` (`id, src, src_in, src_out?, start, end, talking, crop?, seamless?, note`; `src_out` defaults to `src_in` plus the shot's length),
  `lines[]` (`speaker, text, mode on|off, start, end, src_in, src_out, speech_start, speech_end, nonverbal?`),
  `captions[]`, `texts[]` (graphic events), `marks{}`, `static_ok[]`, `silence_ok[]`.
- `rois.json` (reference/lip-sync.md), `--hd` (takes dir), `--root` (for `derived…/` paths), `--score` (current score file).

## Layers
| Layer | Checks (every frame) | Fail / warn |
|---|---|---|
| TECH | codec, frame count, full decode, LUFS, true peak, short-term peaks | duration ≠ plan, decode errors, loudness/peak out of range |
| PICTURE | cut detection vs planned cuts (±1 frame), unplanned jumps, flashes, black, duplicate runs, judder cadence per shot | cut off by a frame, unplanned cut, frozen run ≥ 3 frames; near-still ≥ 4 frames = WARN |
| TIMING | uncropped shots: pixel-match which source frame is on screen | Δ beyond frame quantisation |
| LIPS | per line: mouth active while voiced, longest voice-without-mouth, correlation and best lag; listener stillness; mouth moving with no voice on talking shots; a lip strip per line | coverage < 60% or a gap ≥ 8 frames; listener active ≥ 25% |
| AUDIO | voice vs bed per frame while words play, bed dropouts, clicks at edit points (voice onsets excluded) | per line: > 2 voiced frames under +6 dB = WARN, > 2 under +3 dB = FAIL |
| ASSET | rendered bed vs the current score file (encoder delay compensated) | median r < 0.6 = stale or wrong asset |
| TEXT | caption reading speed, card durations | > 20 chars/s, card < 0.6 s |
| REVIEW | sheets of every frame (cuts outlined), ±3-frame strip per cut | you look at all of them |

Mark intended exceptions in timing.json instead of ignoring warnings: graphic events (`texts`, `marks`) for
entrances on a cut, `seamless: true` for a shot continuing the previous action, `static_ok` for a deliberate freeze,
`silence_ok` for a deliberate drop-out, `nonverbal` for a kiss or laugh.

## The gate
0 FAIL; every WARN read and explained in the notes; every frame sheet, cut strip and lip strip looked at; dialogue
onsets measured on the dialogue stem (whisper word times drift ~0.3 s next to music: use them for presence and order
only). Sanity-test the checker when you add a layer: feed it a wrong input (e.g. an old score) and see it FAIL.

## Hand-off report
What changed and why; measured numbers (loudness, voice over music per line, lip coverage and correlations, cut
accuracy); the WARN list with explanations; what was not verified (nobody listened; taste of music and voices) and
the known limits of the takes; 2–4 paid fixes with prices.
