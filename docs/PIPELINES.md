# Pipelines — when to use which

**This is the authoritative list.** Other documents link here rather than keeping their own
table, because four of them used to disagree with each other and with `pipeline_defs/`.

Everything below is derived from the manifests in `pipeline_defs/`. If a manifest and this
page ever disagree, the manifest wins — and this page is the bug.

---

## Pick in one question

> **Do you already have the footage?**

- **No — it has to be created.** → a *research-led* pipeline. It starts by researching the
  topic and proposing concepts with costs, and gates before spending anything.
- **Yes — I have a recording, a long video, or an existing cut.** → a *brief-led* pipeline.
  There is nothing to research; it starts from a brief about what you have.
- **No, but I don't want to generate it either — use real archive footage.** →
  `documentary-montage`, which retrieves and edits real clips.

## Research-led (4) — you start with a topic

Begin `research → proposal`, and support an optional `sample` sub-stage that renders a short
preview before you commit budget. All four accept a reference video as input.

| Pipeline | Use it for | Stability |
|---|---|---|
| `animated-explainer` | A topic explained end to end — research, narration, visuals, music | production |
| `animation` | Motion graphics, kinetic typography, diagram-led pieces, 3D worlds | production |
| `cinematic` | Trailers, teasers, brand films, mood-led edits | production |
| `character-animation` | A reusable rigged cartoon character that acts | beta |

**Stages** (`character-animation` inserts two of its own):

```
research -> proposal -> script -> scene_plan -> assets -> edit -> compose -> publish
character-animation:  ... script -> character_design -> rig_plan -> scene_plan -> ...
```

## Brief-led (7) — you start with material

Begin at `idea`. No research stage, because the source already answers what the video is.

| Pipeline | Use it for | Stability |
|---|---|---|
| `screen-demo` | Software walkthroughs. Two modes: real capture, or a synthesised terminal (`TerminalScene`) — the idea-director picks based on whether the surface is a real UI or a scriptable CLI | production |
| `hybrid` | Your footage plus generated support graphics | production |
| `avatar-spokesperson` | A digital presenter fronting the piece | production |
| `talking-head` | Footage of a person speaking, cleaned and cut | beta |
| `clip-factory` | One long source into many short social clips | beta |
| `podcast-repurpose` | Podcast audio into audiograms and quote clips | beta |
| `localization-dub` | Subtitles, dubs and translated variants of an existing video | beta |

```
idea -> script -> scene_plan -> assets -> edit -> compose -> publish
```

## Retrieval-led (1)

| Pipeline | Use it for | Stability |
|---|---|---|
| `documentary-montage` | Thematic montage cut from a CLIP-indexed corpus of free stock and open archives (Pexels, Archive.org, NASA, Wikimedia, Unsplash) | beta |

**It is shaped differently from everything else** — five stages, **no `script` and no
`publish`**, and it is the **only pipeline that gates `edit` on a human**:

```
idea -> scene_plan -> assets -> edit -> compose
```

It is also the only one that does not accept a reference video, and the only real-footage
path that needs no paid generation API. Trigger it by asking for a *documentary montage*,
*tone poem*, or *stock-footage collage*, and say **"use real footage only"**.

## Test harness (1)

`framework-smoke` — two stages (`research -> script`), no director skills, no orchestration.
It exists to exercise the framework contracts. Not for production.

---

## Approval gates

Gates come from `human_approval_default` in the manifest. **The manifest value is binding** —
`lib/checkpoint.py` raises a GATE VIOLATION if a gated stage is written `completed` without
`human_approved=True`. Approval is per-gate; an early "go ahead" never covers later ones.

| Pipeline | Gated stages |
|---|---|
| Research-led (`animated-explainer`, `animation`, `cinematic`) | proposal, script, scene_plan, assets, publish |
| `character-animation` | proposal, script, **character_design**, scene_plan, assets, publish |
| All brief-led | idea, script, scene_plan, assets, publish |
| `documentary-montage` | idea, scene_plan, assets, **edit** |
| `framework-smoke` | research, script |

`edit` and `compose` auto-proceed everywhere except `documentary-montage`.

There is one more blocking check that is not a stage gate: a **slideshow-risk `fail`**
(average ≥ 4.0 from `lib/slideshow_risk.py`) blocks at `scene_plan`. See AGENT_GUIDE.md →
Reviewer Protocol.

## Beta means beta

Beta pipelines work but have not been fully audited. Say so when the user picks one.

---

## Reading the manifest

Do not derive paths from the pipeline name. **Take each stage's director skill from its
`skill:` field** and resolve it under `skills/` — `animated-explainer` maps to
`skills/pipelines/explainer/`, so a derived path 404s on the flagship pipeline.

```bash
python -c "
import yaml
d = yaml.safe_load(open('pipeline_defs/animated-explainer.yaml'))
for s in d['stages']:
    print(f\"{s['name']:<16} gate={bool(s.get('human_approval_default')):<5} {s.get('skill')}\")
"
```

## Starting a run

```bash
# 1. see what your machine can actually do
python -c "from tools.tool_registry import registry; import json; registry.discover(); print(json.dumps(registry.provider_menu_summary(), indent=2))"

# 2. zero-key demos, if you just want to see output
make demo
```

Then describe the video. The agent selects the pipeline, runs preflight, and presents concepts
and costs before generating anything.

| You say | It should choose |
|---|---|
| "45-second explainer on why the sky is blue" | `animated-explainer` |
| "90-second doc montage about a city at 4am, real footage only" | `documentary-montage` |
| "cut this 2-hour webinar into shorts" | `clip-factory` |
| "polish this screen recording of our install flow" | `screen-demo` |
| "dub our launch video into Spanish and Hindi" | `localization-dub` |
| "trailer for our launch, cinematic, from these clips" | `cinematic` |
| "explain our architecture with animated diagrams" | `animation` |

## Style, camera, and sound

Pipeline choice is *what*. Three other things decide how it looks:

- **Playbook** (`styles/*.yaml`) — the visual language. Five ship:
  `clean-professional`, `flat-motion-graphics`, `minimalist-diagram`, `premium-minimalist`,
  `anime-ghibli`.
- **Camera** — `skills/meta/shot-grammar.md`: 23 named moves and coverage sets.
- **Sound** — `skills/creative/sound-design.md`: levels, ducking, and the transition cue library.

For hero work also read `skills/meta/taste-direction.md` and `skills/meta/bespoke-composition.md`
(atelier mode) before locking a playbook.
