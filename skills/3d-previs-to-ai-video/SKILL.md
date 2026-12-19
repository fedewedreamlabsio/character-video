---
name: 3d-previs-to-ai-video
description: Use when making an original AI character short that needs believable action (stunts, vehicles, physical comedy, hands on props) and a character that stays on model, e.g. "the AI motion looks floaty", "the character keeps changing", "use three.js or Blender with Seedance or Wan". Stage motion and camera in a grey 3D guide, then let a reference-to-video model paint the look.
---

# 3D previs → AI video

## Overview
3D owns motion, physics, camera and continuity: exact, repeatable and cheap. The video model owns the look: light,
materials and life. A **neutral grey guide** carries the staging into a reference-to-video model without telling it
what anything looks like. The edit turns the takes into a film.

Use the simplest 3D that solves the shot. Procedural shapes in three.js or a free rig are often enough. Paid 3D
assets, Blender and physics come in when a specific shot needs them, not by default.

## Workflow (each step ends with its check)
1. **Story and the hardest moment.** Write the beat map: setup → pressure → choice or action → consequence → new
   state. Name the shot most likely to fail (usually an emotional beat or a physical contact) and pilot it first.
   *Check:* you can say plainly what changes, and why the hardest moment matters.
2. **Canon references.** A character model sheet (views and expressions), a sheet for each key prop and vehicle
   with its states, and location detail studies as separate panels, never one busy scene. Crop sheets per shot
   so no unrelated object, panel or state reaches the model. *Check:* the views agree, and every planned shot has
   a reference for everything in it.
3. **Grey guide.** Drive the three.js (or Blender) scene from explicit time, with the performance on its own
   clock so cuts and ramps stay editable. Save the camera per shot (lens or FOV, position, target). Export a real
   clip from the production camera: not stills, not a debug orbit. *Check:* the clip decodes with the intended
   duration, frame rate and frame count, and you watched it at speed.
4. **Guide quality** (reference/grey-guide-checks.md). Fully grey and smooth: models copy jitter, pops, foot
   sliding and camera snaps, so ease with monotone curves and add shake in the edit, never in the guide. Put
   every acting beat in the guide; the model reproduces its mistakes. *Check:* opening, contact and end frames
   inspected, motion measured around risky moments, and the person you are making it for has seen a labelled
   review reel before anything is paid for.
5. **Opening frames and reference roles.** The opening image must already be a plausible film frame with the
   right expression, gaze, contact, prop state and light. Give each reference one role (identity, facial state,
   environment, composition, grey motion) and keep their order. Use one strongly lit hero reference: two lit
   differently make the light jump mid-shot. *Check:* shot card, opening art, references and guide agree about
   the state that matters.
6. **Prompt** (reference/prompt-template.md). Bind each reference to its job, describe characters by personality
   and where the emotion lives, give a timeline matched to the guide with body and face acting in every beat,
   and end with hard consistency rules.
7. **Pilot, then the rest.** Before paying, read the endpoint's current official limits and price, estimate and
   cap the spend, and freeze the exact inputs (files, prompt, reference order, settings, seed). One take per shot
   answers most questions. Save the job ID the moment it is accepted and resume polling that job; never resubmit
   a job whose outcome is unknown (`scripts/fal.py` does both). Transcribe every take: models speak despite
   "no speech". Fix a problem in the guide or the prompt, not by re-rolling.
8. **Edit.** Assess each complete raw take before cutting around its failures. Pre-render speed ramps and
   freezes, master to about −15 LUFS and −1.5 dBTP, and say what nobody has listened to yet. For dialogue and
   frame-by-frame QA, use the editing-ai-microdramas skill.

## Engines and tools we used (October 2026; check current docs and prices first)
| Job | What we used | What we learned |
|---|---|---|
| Final pass | Wan 3.0 Prime reference-to-video, 720p | Followed the grey guide closely and carried the costume. About $0.14 per output second; guides up to 15 s, up to 10 images |
| Final pass | Seedance 2.5 reference-to-video, 480p | Strong look; about $0.12 per second of input plus output |
| Close-ups | Gemini Omni Flash | Fine for close-ups; in full-body shots it copied the grey mannequin |
| Sheets | Nano Banana Pro (on fal), 2K | Build expressions, details and poses from the model sheet; paint out text labels |
| 3D assets | Rodin v2 (PBR) for hard surfaces; Meshy v6 with rigging and an A-pose for characters | Upload inputs to storage (some models refuse data URIs); build glass and water yourself in Blender |

## If you assemble in Blender
- Clear the generated character's built-in animation clip before posing.
- Anchor props at a bone's head; attach rigid accessories with a `CHILD_OF` constraint and don't also parent them.
- Pose by aiming bones. Seated shins go down and back.
- Clay look: subsurface 0.35, weld → bevel (by angle) → subdivision 1, a fingerprint noise that changes every
  second frame, a warm spot light, a very shallow depth of field, rendered on twos.

## Quick reference
| Need | Do |
|---|---|
| Resumable paid calls | `scripts/fal.py run <endpoint> <out_dir> <job_id> '<json>' --yes` (`@upload:` / `@file:` for inputs; key in `FAL_KEY`) |
| Validate a request for free | send a deliberately invalid body and read the schema errors |
| Grey or colour guide | grey; a colour accent did not help |

## Common mistakes
| Mistake | Fix |
|---|---|
| References only, no driving video | floaty, loose motion: add a grey guide |
| Several hero references lit differently | the light jumps mid-shot: one look reference |
| Video-to-video on footage whose shapes differ from the design | the source shapes bleed back: drive with your own 3D |
| Judging motion from contact sheets | watch playback; motion errors live between frames |
| Pose bugs left in the guide | the model reproduces them faithfully |
| A jittery guide camera | a shaky render: smooth the guide, add shake in the edit |
| A flat, untextured surface behind the action | it becomes empty sky: add windows, signs, structures |
| Flying cars with wheels in neat lanes | the model draws a street: hover pads, staggered lanes, haze |
| One small sheet per object | thin, off-model detail: full canon (model, expressions, details, poses, props) |
| A fight staged without leverage | stage a grab first, then the strike |
| Spending before showing | build free previews first and price each paid step |
