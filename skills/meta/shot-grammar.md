# Shot Grammar

How to make an edit read as cinema rather than as a deck of slides.

Read this at **scene_plan** and again at **edit** for any brief whose delivery promise
involves words like cinematic, trailer, film, documentary, hero, or brand. It is the
companion to `skills/meta/taste-direction.md` (which sets the *look*) — this one sets the
*camera*.

## Why this exists

Products like Higgsfield and Seedance did not win on transitions. They won by turning
cinematography into a **named, closed, reproducible vocabulary** — you pick "crash zoom in"
and you reliably get one — and, in Seedance's case, by holding **multi-shot coverage** of a
single moment consistent across angles.

OpenMontage has had that vocabulary in `scene_plan.schema.json` for a while. What it lacked
was a renderer that honoured it and an editor that cut coverage. Both now exist. This skill
is how you use them.

## 1. Every shot declares its camera

Populate `shot_language` on each scene. It is the contract that now survives all the way to
the renderer — the edit stage copies it onto the cut, and `remotion-composer/src/lib/cameraMoves.ts`
executes it.

```json
"shot_language": {
  "shot_size": "close_up",
  "camera_movement": "dolly_in",
  "lens_mm": 85,
  "lighting_key": "low_key",
  "depth_of_field": "shallow",
  "color_temperature": "warm"
}
```

`camera_movement` is a closed enum of **23 moves**, all of which render:

| Family | Moves | Reads as |
|---|---|---|
| Locked | `static` | Stillness, gravity, a held beat |
| Optical | `zoom_in`, `zoom_out` | Flat, observational — the lens moves, not the camera |
| Travelling | `dolly_in`, `dolly_out` | The camera moves through space. Stronger and more eased than a zoom |
| Violent | `crash_zoom_in`, `crash_zoom_out` | The whole move lands in the first third, then holds. Punctuation, not motion |
| Vertigo | `dolly_zoom_in`, `dolly_zoom_out` | Subject holds size while the world stretches. Dread, revelation. **Use once per video at most** |
| Sweep | `pan_left`, `pan_right`, `tilt_up`, `tilt_down` | Rotational — the camera pivots |
| Travel | `tracking_left`, `tracking_right` | Linear velocity alongside the subject. Distinct from a pan's ease |
| Vertical | `crane_up`, `crane_down` | Height and scale |
| Human | `handheld`, `steadicam` | Presence. `handheld` is jittery; `steadicam` floats |
| Whip | `whip_pan` | Fast sweep with heavy blur. A transition disguised as a shot |
| Circling | `orbital` | Reveals dimension; good on a hero object |
| Focus | `rack_focus` | Blur resolves to sharp. Directs attention without moving |
| Canted | `dutch_angle` | Unease, instability |
| Default | `ken_burns` | Gentle zoom plus drift. The safe fallback — and the reason videos look samey |

**Anything not in the enum is rejected by the schema.** That is deliberate: an unknown name
used to render silently as a plain fade, which is how "cinematic" plans quietly became
slideshows. If a move you want is missing, add it to the enum *and* to `cameraMoves.ts` —
never invent a name and hope.

### Choosing

- Motivate every move. `shot_intent` should say why the camera does what it does. A move
  with no reason scores against you in `weak_motion`.
- Vary the grammar. Three consecutive `ken_burns` scenes is the single clearest slideshow tell.
- Match energy to the beat: `crash_zoom_in` and `whip_pan` are punctuation, `steadicam` and
  `static` are breath. A video that is all punctuation is exhausting.
- Respect the playbook. `minimalist-diagram` and `premium-minimalist` want restraint —
  `dutch_angle` and `crash_zoom` fight their design read.

### Motion blur comes free on the fast moves

`whip_pan`, `crash_zoom_in/out`, `dolly_zoom_in/out` and `orbital` render through
`<CameraMotionBlur>`, which samples the shot at sub-frame times so the smear follows the
actual movement. This is *directional* blur, not a gaussian — measured on a test grid, a
whip pan smears vertical edges 3–5× more than horizontal ones, while a static shot stays
perfectly isotropic. It is what separates a whip pan that reads as a camera from one that
reads as a slide wiping.

You do not switch it on; `motionBlurFor()` decides from the move. It costs render time
(the frame is drawn once per sample), which is why slow moves get none — at ken-burns speed
there is no perceptible blur to add, only cost.

### Speed ramps

`speed_ramp` on a cut is a velocity curve: `[{at: 0, speed: 1}, {at: 0.5, speed: 0.35},
{at: 1, speed: 1}]` slows into the middle of the shot and back out. It is distinct from
`speed`, which is one constant rate.

- On **video** it reseeks the source per frame. Verified: a flat cut consumes 0.96× its
  duration in source, the ramp above consumes 0.48×.
- On a **still** the footage cannot slow, so the *camera move* ramps instead — which reads
  as the same beat.

Ramp into the moment you want felt, not everything. A video where every shot ramps has no
emphasis left. Pair the slow section with the beat (`beat_analyzer`) and an `impact` cue
(`skills/creative/sound-design.md`) and the three land together — that stacking, not any
single effect, is what a CapCut edit is doing.

## 2. Cut coverage, not slides

This is the structural difference between film and a deck.

Film cuts between **several shots of the same moment** — wide, then over-shoulder, then
close. The subject persists; only the vantage changes. A slideshow cuts between **unrelated
pictures**. If every scene is one visual, the edit can only ever do the second thing, no
matter how good the transitions are.

Use `coverage` on a scene when a beat deserves more than one angle:

```json
{
  "id": "scene_04",
  "description": "The founder realises the number is wrong",
  "start_seconds": 12.0,
  "end_seconds": 18.0,
  "coverage": [
    { "shot_language": { "shot_size": "wide",          "camera_movement": "static"   },
      "weight": 0.4, "shot_intent": "establish the room and the silence" },
    { "shot_language": { "shot_size": "over_shoulder", "camera_movement": "handheld" },
      "weight": 0.35, "shot_intent": "put the viewer at his shoulder, on the screen" },
    { "shot_language": { "shot_size": "close_up",      "camera_movement": "dolly_in" },
      "weight": 0.25, "shot_intent": "land the realisation on his face" }
  ]
}
```

Rules:

- **2 to 6 entries.** More than that inside one beat is churn, not coverage.
- `weight` is a share of the scene's duration and is **normalised** — the values need not
  sum to 1.
- `source` is optional. Omit it and every angle reframes the scene's own asset — **reframing
  one still is still coverage**, and it is the cheapest way to break a slideshow with zero
  extra generation cost.
- Go wide to tight, or tight to wide. Jumping wide → close → wide → close reads as
  indecision.
- Do not cross the line. Two consecutive `over_shoulder` shots from opposing sides of the
  same conversation will feel wrong even though nothing in the schema forbids it.

### Expanding coverage at the edit stage

`coverage` is a planning-time construct. `edit_decisions.cuts[]` stays flat. At the edit
stage, expand each covered scene into one cut per entry:

1. Normalise the weights across the set.
2. Split the scene's `start_seconds` → `end_seconds` span by those normalised weights.
3. Emit one cut per entry, each carrying that entry's `shot_language` verbatim onto the cut.
4. `source` falls back to the scene's asset when the entry omits it.
5. Cuts inside a coverage set use `transition_in: "cut"`. Coverage is *cut* together — a
   dissolve between two angles of the same moment reads as a mistake.

## 3. Check yourself

Run `lib/slideshow_risk.py` at scene_plan and again at edit. A verdict of **`fail`**
(average ≥ 4.0) is the reviewer's one **blocking** finding — see AGENT_GUIDE.md → Reviewer
Protocol. The two dimensions this skill moves most are `weak_motion` (moves without
justification) and `repetition` (the same shot size and move over and over); `coverage` is
the most direct lever on both.

Ask the closing question honestly: *if I muted this and showed it to an editor, would they
call it a film or a deck?*
