# Reference-to-video prompt template

Written for Seedance 2.5 reference-to-video; the same structure worked with Wan 3.0 Prime. Check how your endpoint
names its references: fal uses `@Image1` and `@Video1`, Runway's Seedance uses `@image1` and `@video1`.

```
Create a <N>-second cinematic <style> <genre> shot in vertical 9:16, titled <TITLE>.

@Video1 is the blockout: follow its camera moves, cuts, framing, timing and the characters' motion beat for beat.
It is grey only because it is a blockout - do not copy its grey look, flat lighting or simplified shapes.
Use @Image1 as the strict reference for <character>, @Image2 for <vehicle/prop>, @Image3 for <detail>.
Preserve exact designs, proportions and colours in every shot.

CHARACTERS:
<NAME> is <appearance anchors>. Personality: <how they behave>. <Which part carries the emotion.>

SETTING:
<One location, materials, light; list the props the action will use>. Keep the geography consistent.

STYLE:
<camera system, lens, light, grain, motion blur, depth of field>

ACTION TIMELINE (matches @Video1):
0.0-1.3  <shot size, lens, camera move>: <action> <body acting> <facial emotion>
...

CAMERA: Follow @Video1 exactly for every cut and camera move. Never invent extra cuts.
AUDIO: <diegetic sounds bridging cuts>; no music or dialogue unless wanted.
CONSISTENCY RULES:
<exact counts>, <who holds what in which hand>, <identity anchors always visible>, no extra characters, no text,
no style change.
```

## What made the difference
1. **Direct, don't describe.** A parts list ("black tank with gold flame stripe…") does little. Video models
   respond to cinematography and performance: lens, camera move, light, what moves, emotion, cause and effect.
2. **Bind every reference to its job.** "@Video1 is the blockout: follow its motion… do not copy its grey look";
   "@Image1 for the rider".
3. **Never pass an unrelated image.** The model blends it in: our goldfish pilot came out wearing the knight's wig
   and boots.
4. **Name the emotion carrier** when the face is unusual: "The goldfish is the face of the character: all emotion
   is read from the fish." Adding facial emotion and body acting to every beat gave better acting.
5. **One strongly lit hero reference.** With a warm and a cool hero image, the take opened as a still of one and
   jumped in lighting.
6. **Consistency rules last,** as hard bullets: counts, which hand holds what, "no human face anywhere", "no text".
7. **For repaints:** "Keep EXACTLY … change ONLY …". Image models drift back to their preferred pose, so a repaint
   works when the input already has the right pose and you ask for a minimal fix.
