/**
 * Transition registry.
 *
 * `@remotion/transitions` has been a declared dependency of this package for a
 * long time and was never imported once. Scenes rendered as non-overlapping
 * <Sequence>s, so a cross-scene transition was not structurally possible, and
 * the only transition code was a per-clip opacity ramp — a dip to the background
 * rather than a crossfade. Every name that was not "cut" or "none" produced the
 * exact same dip, which is why `dissolve`, `fade_to_black`, `wipe` and `slide`
 * were indistinguishable in output.
 *
 * This module maps the agent-facing names in edit_decisions.schema.json onto
 * real presentations. Names are validated by that schema's enum, so an
 * unsupported name now fails at the artifact boundary instead of silently
 * degrading to a fade.
 */
import type { TransitionPresentation } from "@remotion/transitions";
import { fade } from "@remotion/transitions/fade";
import { slide } from "@remotion/transitions/slide";
import { wipe } from "@remotion/transitions/wipe";
import { flip } from "@remotion/transitions/flip";
import { clockWipe } from "@remotion/transitions/clock-wipe";
import { iris } from "@remotion/transitions/iris";

/** Names accepted on cut.transition_in / cut.transition_out. */
export type TransitionName =
  | "cut"
  | "none"
  | "fade"
  | "fade_in"
  | "fade_out"
  | "fade_to_black"
  | "dissolve"
  | "slide"
  | "slide_left"
  | "slide_right"
  | "slide_up"
  | "slide_down"
  | "wipe"
  | "wipe_left"
  | "wipe_right"
  | "wipe_up"
  | "wipe_down"
  | "flip"
  | "clock_wipe"
  | "iris";

export const TRANSITION_NAMES: readonly TransitionName[] = [
  "cut", "none",
  "fade", "fade_in", "fade_out", "fade_to_black", "dissolve",
  "slide", "slide_left", "slide_right", "slide_up", "slide_down",
  "wipe", "wipe_left", "wipe_right", "wipe_up", "wipe_down",
  "flip", "clock_wipe", "iris",
] as const;

/** Names that mean "no transition at all" — a straight cut. */
const HARD = new Set<string>(["cut", "none", "hard", ""]);

/** Legacy / kebab spellings seen in existing artifacts and director skills. */
const ALIASES: Record<string, TransitionName> = {
  "fade-to-black": "fade_to_black",
  fadetoblack: "fade_to_black",
  "fade-in": "fade_in",
  "fade-out": "fade_out",
  crossfade: "dissolve",
  "cross-fade": "dissolve",
  "clock-wipe": "clock_wipe",
  clockwipe: "clock_wipe",
  "slide-left": "slide_left",
  "slide-right": "slide_right",
  "slide-up": "slide_up",
  "slide-down": "slide_down",
  "wipe-left": "wipe_left",
  "wipe-right": "wipe_right",
  "wipe-up": "wipe_up",
  "wipe-down": "wipe_down",
};

/** Normalise an arbitrary string to a known name; unknown falls back to "fade". */
export function normalizeTransition(raw?: string | null): TransitionName {
  if (raw === undefined || raw === null) return "cut";
  const key = String(raw).trim().toLowerCase();
  if (HARD.has(key)) return "cut";
  if (ALIASES[key]) return ALIASES[key];
  const snake = key.replace(/[\s-]+/g, "_");
  return (TRANSITION_NAMES as readonly string[]).includes(snake)
    ? (snake as TransitionName)
    : "fade";
}

export function isHardCut(raw?: string | null): boolean {
  return normalizeTransition(raw) === "cut";
}

/**
 * Presentations are generic over their own prop types (IrisProps, WipeProps, ...),
 * and those types do not overlap, so a heterogeneous registry cannot be typed more
 * precisely than this. TransitionSeries.Transition accepts the same shape.
 */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type AnyTransitionPresentation = TransitionPresentation<any>;

export interface TransitionContext {
  width: number;
  height: number;
}

/**
 * Resolve a name to a presentation, or null for a hard cut.
 *
 * `dissolve` and `fade_to_black` are deliberately different operations: a
 * dissolve blends two images directly, while a fade passes through the
 * background. Collapsing those into one dip was the old bug.
 */
export function resolveTransition(
  raw: string | null | undefined,
  ctx: TransitionContext,
): AnyTransitionPresentation | null {
  const name = normalizeTransition(raw);
  const { width, height } = ctx;

  switch (name) {
    case "cut":
      return null;

    // Dissolve: both scenes visible at once, one resolving into the other.
    // The entering scene fades up over the outgoing one, which is held.
    case "dissolve":
    case "fade":
      return fade();

    // Fade through the background. In film a fade goes to or from black, which
    // is a different operation from a dissolve between two images — the old
    // renderer collapsed both into one dip and that is what made every
    // transition name look identical.
    case "fade_to_black":
    case "fade_in":
    case "fade_out":
      return fade({ shouldFadeOutExitingScene: true });

    case "slide":
    case "slide_left":
      return slide({ direction: "from-right" });
    case "slide_right":
      return slide({ direction: "from-left" });
    case "slide_up":
      return slide({ direction: "from-bottom" });
    case "slide_down":
      return slide({ direction: "from-top" });

    case "wipe":
    case "wipe_left":
      return wipe({ direction: "from-right" });
    case "wipe_right":
      return wipe({ direction: "from-left" });
    case "wipe_up":
      return wipe({ direction: "from-bottom" });
    case "wipe_down":
      return wipe({ direction: "from-top" });

    case "flip":
      return flip();

    case "clock_wipe":
      return clockWipe({ width, height });

    case "iris":
      return iris({ width, height });

    default:
      return fade();
  }
}
