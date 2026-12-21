# Character Video

Three agent skills for short AI character films. We wrote them while making our own AI shorts, and kept what held
up across several productions: what to stage in 3D before you generate, how to cut AI takes into a film, and how to
test a new format cheaply before you pitch it.

For product demos, launch videos and explainers, use the sister skill
[Product Video](https://github.com/fedewedreamlabsio/product-video) instead.

| Skill | Use it when |
|---|---|
| [`3d-previs-to-ai-video`](skills/3d-previs-to-ai-video/SKILL.md) | A character short needs believable action (stunts, vehicles, physical comedy, hands on props) and the character must stay on model. Stage motion and camera in a grey three.js or Blender guide, then let a reference-to-video model (Seedance, Wan) paint the look. |
| [`editing-ai-microdramas`](skills/editing-ai-microdramas/SKILL.md) | You are cutting AI takes with dialogue into a microdrama, teaser, ad or episode in Tesseract. Covers lip sync, music, frame-by-frame QA and editing what you have before you generate more. |
| [`finding-ai-video-formats`](skills/finding-ai-video-formats/SKILL.md) | You are exploring new short-form formats for a brand or client. Show small finished tests first, then pitch. |

## Try a shot on paper

Take a character reaching for a cup. Before generating a take, mark the frame where the fingers touch the handle and the frame where the cup leaves the table. Watch those frames in the rough 3D version. If the cup moves first, fix the timing there.

Use the [staging checklist](skills/3d-previs-to-ai-video/reference/grey-guide-checks.md) before generation and the [frame review guide](skills/editing-ai-microdramas/reference/frame-qa.md) when you cut the result.

## Install in Claude Code

```
/plugin marketplace add fedewedreamlabsio/character-video
/plugin install character-video@character-video
```

The skills then load when a task matches them. To start one by hand, type
`/character-video:3d-previs-to-ai-video` (or the name of another skill).

## Install in Codex

```sh
git clone https://github.com/fedewedreamlabsio/character-video.git
mkdir -p "${CODEX_HOME:-$HOME/.codex}/skills"
cp -R character-video/skills/* "${CODEX_HOME:-$HOME/.codex}/skills/"
```

If you already have a skill folder with one of these names, keep your copy and compare the two before replacing it.
In Codex, invoke a skill by name, for example `$3d-previs-to-ai-video`, with the story, the shot and what you want
the viewer to see.

## Other agents

Each skill is a plain Markdown file. Point the agent at the skill's `SKILL.md`; the files in `reference/` and
`scripts/` are linked from there. For Claude Code without the plugin, copy a skill's folder into `~/.claude/skills/`.

## What the scripts need

| Skill | Needs |
|---|---|
| `3d-previs-to-ai-video` | Python 3 for `scripts/fal.py` (standard library only) and a [fal](https://fal.ai) key in `FAL_KEY`, or in a file named by `FAL_KEY_FILE` that only you can read. three.js or Blender for the grey guide. |
| `editing-ai-microdramas` | Python 3 with numpy and Pillow, and ffmpeg/ffprobe on the PATH. Tesseract (the `tsrct` command) for the edit. `qa.py` also needs the `whisper` command (`pip install openai-whisper`). `loops.py` needs the Apple Loops that install with GarageBand or Logic Pro on a Mac; set `APPLE_LOOPS_DIR` if they live elsewhere. Set `LABEL_FONT` to choose the font on contact sheets. |
| `finding-ai-video-formats` | No scripts. It uses the tools of the other two skills. |

## Costs and prices

The video models cost money for each second they generate. The prices, model names and limits in these skills are
the ones we saw in October 2026. They change often, so check the provider's current page before a paid run.

`fal.py` will not send a paid request unless you add `--yes`. It writes a record of each job before it sends the
request, so if you run the same command again it picks up the same job instead of paying twice.

## Licence

MIT. See [LICENSE](LICENSE).

More field notes on agent tools and workflows at [Starkslab](https://starkslab.com/).
