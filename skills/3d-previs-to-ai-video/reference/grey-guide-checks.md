# Grey guide checks

The grey guide is a staging proposal: camera, geography, body and gaze direction, prop paths and contact timing.
Finished references and the prompt carry the look and the acting nuance a neutral proxy can't show. Check the
generated take against both.

| Part | Standard |
|---|---|
| Time | Scene state comes from an explicit frame or time; intentional randomness is seeded. Action time is separate from edit time when cuts or ramps need it. |
| Geometry | Proportions and silhouettes fit the shot. A proxy adds no conflicting species, vehicle or prop cues. |
| Camera | Saved lens or FOV, position, target or path, frame size and motion intent. Fixed means fixed. |
| Body and contact | A connected hierarchy, plausible support and pivots, continuous reach, grip and release, and leverage in actions. |
| Motion | Authored starts, transitions and settles. No unintended jitter, pops, floor sliding, intersections or clamped camera snaps. Purposeful impacts stay. |
| Framing | Face, hands, contacts and the full prop destination stay readable. Check the actual projected clearance. |
| Rendering | Neutral grey where the guide describes geometry, useful depth and scale cues, and no text, colour or style that competes with the references. |
| Reproducibility | The editable scene, shot and event data, the render command and version, clip metadata and file hashes are kept. |

## Before you call the guide ready
- Export an actual clean driving clip; stills and a source script don't substitute for it.
- Watch the full export at speed. Inspect the opening, contact and destination frames.
- Measure motion around the risky moments (for example, the residual after fitting a local quadratic to each
  tracked point). Don't apply one fixed threshold to a locked shot and a whip pan alike.
- Keep labels on an internal review reel only, never on the clip the model receives.
- A debug orbit or alternate angle helps find contact and silhouette problems, but the exported clip uses the
  production camera.

A good guide means the input is ready. It does not mean the generated performance will pass.
