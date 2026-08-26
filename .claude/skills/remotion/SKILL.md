---
name: remotion
description: Toolkit-specific Remotion patterns — custom transitions, shared components, and project conventions. For core Remotion framework knowledge (hooks, animations, rendering, etc.), see the `remotion-official` skill.
---

# Remotion — Toolkit Extensions

> **Core Remotion knowledge** lives in `.claude/skills/remotion-official/` (synced from the official [remotion-dev/skills](https://github.com/remotion-dev/skills) repo). This file covers **toolkit-specific** patterns only.

## Shared Components

Reusable video components in `lib/components/`. Import in templates via:

```tsx
import { AnimatedBackground, SlideTransition, Label } from '../../../../lib/components';
```

| Component | Purpose |
|-----------|---------|
| `AnimatedBackground` | Floating shapes background (variants: subtle, tech, warm, dark) |
| `SlideTransition` | Scene transitions (fade, zoom, slide-up, blur-fade) |
| `Label` | Floating label badge with optional JIRA reference |
| `Vignette` | Cinematic edge darkening overlay |
| `LogoWatermark` | Corner logo branding |
| `SplitScreen` | Side-by-side video comparison |
| `NarratorPiP` | Picture-in-picture presenter overlay |
| `Envelope` | 3D envelope with opening flap animation |
| `PointingHand` | Animated hand emoji with slide-in and pulse |
| `MazeDecoration` | Animated isometric grid decoration for corners |

## Transitions

Scene-to-scene transitions live in `remotion-composer/src/lib/transitions.ts`, which maps
the names allowed by `edit_decisions.schema.json` onto real `@remotion/transitions`
presentations: `fade`, `dissolve`, `fade_to_black`, `slide` (4 directions), `wipe`
(4 directions), `flip`, `clock_wipe`, `iris`, plus `cut`/`none` for a hard cut.

The `Explainer` composition applies them automatically in `SceneLayer` — you do not wire
transitions by hand for the standard pipeline. Names are validated by the schema enum, so an
unsupported name fails at the artifact boundary rather than silently rendering as a fade.

There is **no** custom effects library (`glitch`, `lightLeak`, `checkerboard` etc.) in this
repo — those are HyperFrames registry blocks, not Remotion presentations. See
`.agents/skills/hyperframes-registry/`.

### Using TransitionSeries directly (atelier / bespoke compositions)

```tsx
import { TransitionSeries, linearTiming } from '@remotion/transitions';
import { resolveTransition } from './lib/transitions';
// Or import an official presentation directly:
import { slide } from '@remotion/transitions/slide';

<TransitionSeries>
  <TransitionSeries.Sequence durationInFrames={90}>
    <TitleSlide />
  </TransitionSeries.Sequence>
  <TransitionSeries.Transition
    presentation={slide({ direction: 'from-right' })}
    timing={linearTiming({ durationInFrames: 30 })}
  />
  <TransitionSeries.Sequence durationInFrames={120}>
    <ContentSlide />
  </TransitionSeries.Sequence>
</TransitionSeries>
```

### Available Transitions

Defined in `remotion-composer/src/lib/transitions.ts`, and validated by the
`transition_in` / `transition_out` enum in `schemas/artifacts/edit_decisions.schema.json`.

| Name | Renders as | Best for |
|------|-----------|----------|
| `cut`, `none` | Hard cut, no overlap | The default. Most cuts should be cuts |
| `dissolve`, `fade` | True crossfade, both scenes visible | Time passage, emotional sibling shots |
| `fade_to_black`, `fade_in`, `fade_out` | Dip through the background | Act breaks, opening and closing |
| `slide`, `slide_left/right/up/down` | New scene pushes the old out | Lateral moves, list progressions |
| `wipe`, `wipe_left/right/up/down` | New scene sweeps over the old | Location or topic changes |
| `flip` | 3D card flip | Before/after, comparisons |
| `clock_wipe` | Radial sweep | Time-related content |
| `iris` | Circular mask from centre | Focus onto one subject, classic outros |

An unsupported name is rejected by the schema rather than silently rendering as a fade —
that silent degradation is why every transition used to look identical.

Effects like glitch, RGB split, light leak, pixelate and checkerboard are **HyperFrames
registry blocks**, not Remotion presentations — see `.agents/skills/hyperframes-registry/`.

### Transition Examples

```tsx
// Time passage between two related shots
resolveTransition('dissolve', { width, height })

// Act break — dip through the background
resolveTransition('fade_to_black', { width, height })

// Topic change with direction
resolveTransition('wipe_left', { width, height })

// Focus down onto one subject / classic outro
resolveTransition('iris', { width, height })
```

In the standard pipeline you never call this directly — set `transition_in` on the cut and
`SceneLayer` resolves it.

### Transition Duration Guidelines

| Type | Frames | Notes |
|------|--------|-------|
| Quick cut | 15-20 | Fast, punchy |
| Standard | 30-45 | Most common |
| Dramatic | 50-60 | Slow reveals |
| Glitch effects | 20-30 | Should feel sudden |
| Light leak | 45-60 | Needs time to sweep |

## Toolkit Best Practices

1. **Frame-based animations only** — Avoid CSS transitions/animations; they cause flickering during render
2. **Use fps from useVideoConfig()** — Make animations frame-rate independent
3. **Clamp interpolations** — Use `extrapolateRight: 'clamp'` to prevent runaway values
4. **Use OffthreadVideo** — Better performance than `<Video>` for complex compositions
5. **delayRender for async** — Always block rendering until data is ready
6. **staticFile for assets** — Reference files from `public/` folder correctly
7. **All projects use 30fps** — Timing: frames = seconds × 30
8. **playbackRate must be constant** — For variable/extreme speeds, pre-process with FFmpeg

## Project Timing Conventions

| Scene Type | Duration | Notes |
|------------|----------|-------|
| Title | 3-5s (90-150f) | Logo + headline |
| Overview | 10-20s | 3-5 bullet points |
| Demo | 10-30s | Adjust playbackRate to fit |
| Stats | 8-12s | 3-4 stat cards |
| Credits | 5-10s | Quick fade |

**Pacing:** ~150 words/minute for voiceover. Voiceover drives timing.

## Advanced API

For detailed API documentation on all hooks, components, renderer, Lambda, and Player APIs, see [reference.md](reference.md).

## License Note

Remotion has a special license. Companies may need to obtain a license for commercial use. Check https://remotion.dev/license

---

## Feedback & Contributions

If this skill is missing information or could be improved:

- **Missing a pattern?** Describe what you needed
- **Found an error?** Let me know what's wrong
- **Want to contribute?** I can help you:
  1. Update this skill with improvements
  2. Create a PR to github.com/digitalsamba/claude-code-video-toolkit

Just say "improve this skill" and I'll guide you through updating `.claude/skills/remotion/SKILL.md`.
