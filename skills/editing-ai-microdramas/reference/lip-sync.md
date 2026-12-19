# Lip sync by editing

Generated talking takes (gen4.5 and similar image-to-video without audio) move the mouth in a generic rhythm. The voice
line comes from TTS separately. Editing can make the two agree as well as the take allows; it cannot make a mouth
articulate words it never formed. Measure, place, then look.

## Placement rules (the build should refuse violations)
- **On camera**: the phrase plays only while the speaker's mouth is moving in that shot.
- **Off camera**: the phrase plays over a listener whose mouth is closed (QA: listener mouth active on < 25% of
  voiced frames; aim for 0%).
- Never a phrase over a shot where a different character talks. No overlapping phrases.
- Split long lines at their pauses; place each phrase by its **first sound** (voice slice trimmed to the sound,
  not the file start). A sentence that starts before the mouth opens gets split there ("Clearly," | "you two…").
- 6 ms fade in/out on every voice slice (a hard slice edge clicks).
- Captions follow the phrases (word groups), never more than 2 frames across a cut.

## Mouth regions (rois.json)
Measure with `grid.py <take> <t>… --crop x,y,w,h --step 50 --scale 0.6` on frames where the mouth is open.
Two forms, in full-resolution source pixels:
```json
{"r09": {"marco": {"t": 0.3, "face": [380, 650, 320, 420], "mouth": [95, 355, 140, 50]}},
 "r02": {"lena": {"keys": [[0.0, 313, 790], [0.5, 420, 810], [2.25, 270, 755]], "size": [110, 80], "refine": 10}}}
```
- `face` + `mouth` (relative to the face box): the face is tracked by normalised cross-correlation. Fine for
  steady heads.
- `keys` (mouth centre at times, interpolated) + `size`: for fast, turning heads (a yell). Whole-face tracking
  drifted onto the cheek there and reported "voice without mouth" on 90% of frames — a tracker error, not a sync error.
- **Before trusting any number, render the strip** (`lips.py strip …`) and look: the green box must sit on the lips
  in every frame. Red bar = openness (dark-cavity fraction), blue = frame-to-frame motion, yellow = voice.

Calibrated thresholds (mean absolute change of the mouth box, 0–255, half resolution): talking takes have a median
of 10–15 per frame; a still listener stays under ~7.5 at the 90th percentile → "moving" = above 8.

## Choosing windows
- `lipalign.search(take, char, cfg, phrases, n_out, k0_range, speeds)` scores every first source frame (and speed)
  by correlating mouth signal (openness + ½ motion, z-scored) with voice RMS per frame. Use it for each talking
  shot; it moved one window 4 frames and turned a slowed shot from r = −0.19 to +0.45.
- `lipalign.py timing.json rois.json --root . --hd <takes>` then suggests per-phrase nudges within ±3 frames,
  only when the gain is clear (Δr ≥ 0.15 and r ≥ 0.35) and the speech stays inside the shot.
- Slow motion on a talking shot: the voice stays at normal speed, so search the speed too; 0.8× worked, keep
  on-camera dialogue near real time and save slow motion for listeners and reactions.

Reading correlations: ≥ 0.6 strong (syllables visibly land); 0.3–0.6 acceptable; ≈ 0 the mouth moves but not on
the syllables (reads as talking, not as those words); negative = wrong window, fix it.

## When editing is not enough
If a key line stays near r ≈ 0 in every window, only a lip-synced generation fixes it: Seedance 2.5 with the actual
voice file as its audio reference (about 30 Runway credits a second at 720p in October 2026), or Runway's avatar
endpoints (`/v1/avatars` + `/v1/avatar_videos`, model `gwm1_avatars`; untested by us, so price and test them first).
Propose it with the price; don't spend without approval.
