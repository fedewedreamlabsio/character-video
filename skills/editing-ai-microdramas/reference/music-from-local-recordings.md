# Music from local recordings

A synthesized score reads as cheap; a library score cut to picture reads as produced. A Mac with GarageBand or
Logic Pro already has recorded instruments.

## Sources
- **Apple Loops** — `/Library/Audio/Apple Loops/Apple/` (GarageBand basic set: 1,745 loops). Categories include
  Strings (pizzicato, ensembles, orchestra hits), Keyboards (many acoustic pianos), Horn/Wind, Mallets, pads,
  drones, sound effects. Metadata (category, key, key type, beats, descriptors) sits in each CAF's `uuid` chunk;
  `loops.py index` reads it, `loops.py find --cat … --key … --type minor --bpm 60-90 --desc Acoustic` searches it.
- **GarageBand sampled instruments** — `/Library/Application Support/GarageBand/Instrument Library/Sampler/Sampler Files/`:
  String Ensemble, French Horns, Horn / Clarinet / Flute / Tuba solo, Trumpets, Trombones, Alto Sax, Upright Jazz
  Bass, Fingerstyle Electric Bass. The solo instruments keep one WAV per recorded note, named by pitch
  (e.g. `Flute Solo/Flute_LV_na_sus_mf/FL1-L_LV_na_sus_mf_E4.wav`; other folders use coded names — check) → play a
  melody note by note: nearest sample, re-pitched ≤ 1 semitone by resampling, shaped release.
- Licence: read Apple's current software licence before you use these sounds. When we checked, it allowed them in
  your own original soundtracks but not redistributed on their own. Say so when a client deliverable uses them.

## "Listening" without ears
`audition.py <file|loop name> --out dir` renders waveform, log spectrogram, beat grid, chroma over time, estimated key
and onsets. Use it to: confirm the excerpt you cut (metadata key and the actual excerpt can disagree — trust chroma
of the excerpt), find hit/onset times to sync on (`onsets` list), check two cues that meet share a key, and look at
the final mix and the music stem against shot and dialogue markers. It does not judge taste: say the music needs a
human listen.

## Scoring to picture (what worked)
- One idea per scene, hard switches at scene cuts: orchestral hits under a fight, deadpan pizzicato under a
  mediator, piano + pad for a confession, silence on a twist, swell into the reveal, a big hit on the freeze.
- Put hits on picture events: first frame, title, slam, end freeze. Align the loop's own onset (from analysis), not
  its file start.
- Tie a motif to the story and give it to a real instrument: Lena's three hummed notes on solo flute, landing on
  the words "Same three notes", interrupted by the phone buzz before the third note, completed under the brand tag.
- A twist lands harder after a hard stop (12 ms fade) that also kills reverb tails.
- Synthesize only what libraries lack: a sub-boom with a 2nd harmonic and a heartbeat (weight on phone speakers).
- Write a cue sheet (time, cue, source) next to the score; QA and notes use it.

## Levels
- Place every cue at an RMS reference (`ref_db`), no peak normalisation (a louder piano attack would otherwise pull
  the whole score down); master trim + look-ahead limiter at −1.5 dBFS.
- Duck −5 dB under speech (60 ms down before the first sound, 300 ms back up).
- Targets: voice 12–20 dB over the music per line (median, QA AUDIO layer); final −15 ±1.5 LUFS, ≤ −1 dBTP.
- A sustained melodic note under the next line masks it: end it in the pause.

## When local recordings don't fit
Bespoke cues from Runway `seed_audio` (about 8 credits a cue in October 2026; it can take a motif as `@Audio1`) or
sound effects from `eleven_text_to_sound_v2` (about 1 credit a second): propose them with the price after the user
has heard the local score.
