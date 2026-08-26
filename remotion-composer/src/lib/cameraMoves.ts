/**
 * Named camera-move library.
 *
 * Turns the `shot_language.camera_movement` vocabulary (scene_plan.schema.json /
 * edit_decisions.schema.json) into concrete, renderable motion. Before this module the
 * renderer implemented seven pan/zoom variants and silently ignored every other name in
 * the enum — `dolly_in`, `whip_pan`, `rack_focus`, `crane_up`, `steadicam` and `orbital`
 * were prompt words with no executor.
 *
 * Every move is a pure function of progress and frame, so renders stay deterministic.
 * Handheld jitter uses the same seeded-sine trick as ParticleOverlay, never Math.random().
 */

/** Canonical snake_case moves — mirrors the shot_language.camera_movement enum. */
export type CameraMove =
  | "static"
  | "pan_left"
  | "pan_right"
  | "tilt_up"
  | "tilt_down"
  | "dolly_in"
  | "dolly_out"
  | "tracking_left"
  | "tracking_right"
  | "crane_up"
  | "crane_down"
  | "handheld"
  | "steadicam"
  | "whip_pan"
  | "orbital"
  | "zoom_in"
  | "zoom_out"
  | "rack_focus"
  | "dolly_zoom_in"
  | "dolly_zoom_out"
  | "crash_zoom_in"
  | "crash_zoom_out"
  | "dutch_angle"
  | "ken_burns";

export const CAMERA_MOVES: readonly CameraMove[] = [
  "static", "pan_left", "pan_right", "tilt_up", "tilt_down",
  "dolly_in", "dolly_out", "tracking_left", "tracking_right",
  "crane_up", "crane_down", "handheld", "steadicam", "whip_pan",
  "orbital", "zoom_in", "zoom_out", "rack_focus",
  "dolly_zoom_in", "dolly_zoom_out", "crash_zoom_in", "crash_zoom_out",
  "dutch_angle", "ken_burns",
] as const;

export interface CameraState {
  /** Outer scale. */
  scale: number;
  /** Horizontal offset in px. */
  translateX: number;
  /** Vertical offset in px. */
  translateY: number;
  /** Roll in degrees. */
  rotate: number;
  /**
   * Gaussian blur in px — *focus* blur only (rack focus). Motion smear is not
   * done here; see motionBlurFor, which uses real sub-frame sampling.
   */
  blurPx: number;
  /**
   * Inverse scale for an inner layer. Only leaves 1 for the dolly-zoom pair, where the
   * subject must hold its size while the field of view changes. On a flat still this is
   * an approximation of the Vertigo effect — a true one needs depth separation.
   */
  counterScale: number;
}

export const NEUTRAL_CAMERA: CameraState = {
  scale: 1, translateX: 0, translateY: 0, rotate: 0, blurPx: 0, counterScale: 1,
};

/** Legacy kebab-case names that predate the shot_language vocabulary. */
const LEGACY_ALIASES: Record<string, CameraMove> = {
  "zoom-in": "zoom_in",
  "zoom-out": "zoom_out",
  "pan-left": "pan_left",
  "pan-right": "pan_right",
  "ken-burns": "ken_burns",
  "ken-burns-slow-zoom": "ken_burns",
  parallax: "steadicam",
  none: "static",
  "drift-up": "crane_up",
  "drift-down": "crane_down",
};

/**
 * Accept snake_case, kebab-case or spaced input and return a known move.
 * Unknown names fall back to ken_burns — the schema enum is what rejects typos loudly.
 */
export function normalizeCameraMove(raw?: string | null): CameraMove {
  if (!raw) return "ken_burns";
  const key = String(raw).trim().toLowerCase();
  if (LEGACY_ALIASES[key]) return LEGACY_ALIASES[key];
  const snake = key.replace(/[\s-]+/g, "_");
  return (CAMERA_MOVES as readonly string[]).includes(snake)
    ? (snake as CameraMove)
    : "ken_burns";
}

const easeOutCubic = (t: number): number => 1 - Math.pow(1 - t, 3);
const easeInOutCubic = (t: number): number =>
  t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
/** Very front-loaded — the whole move lands early, then settles. */
const easeOutQuint = (t: number): number => 1 - Math.pow(1 - t, 5);

/** Deterministic pseudo-random, matching ParticleOverlay's approach. */
const seeded = (n: number): number => {
  const x = Math.sin(n * 12.9898 + n * 78.233) * 43758.5453;
  return x - Math.floor(x);
};

/** Smooth seeded noise in [-1, 1] — continuous, so handheld reads as motion not static. */
const noise = (t: number, seed: number): number => {
  const i = Math.floor(t);
  const f = t - i;
  const a = seeded(i + seed * 97.13);
  const b = seeded(i + 1 + seed * 97.13);
  const smooth = f * f * (3 - 2 * f);
  return (a + (b - a) * smooth) * 2 - 1;
};

export interface CameraMoveOptions {
  move: CameraMove;
  /** 0 to 1 across the shot. */
  progress: number;
  /** Current frame — drives time-based jitter. */
  frame: number;
  fps: number;
  /** Per-shot seed so two handheld shots do not shake identically. */
  seed?: number;
  /** Global multiplier; a playbook with low motion_intensity can damp everything. */
  intensity?: number;
}

/** Resolve a named move into a concrete transform state. */
export function computeCameraState(opts: CameraMoveOptions): CameraState {
  const { move, frame, fps } = opts;
  const p = Math.min(1, Math.max(0, opts.progress));
  const seed = opts.seed ?? 1;
  const k = opts.intensity ?? 1;
  const s: CameraState = { ...NEUTRAL_CAMERA };
  const seconds = fps > 0 ? frame / fps : 0;

  switch (move) {
    case "static":
      break;

    // Optical zoom: scale only, no parallax. Reads flat, by design.
    case "zoom_in":
      s.scale = 1 + easeInOutCubic(p) * 0.18 * k;
      break;
    case "zoom_out":
      s.scale = 1 + (1 - easeInOutCubic(p)) * 0.18 * k;
      break;

    // Dolly: physically moving in. Stronger than zoom, eased, with a touch of rise.
    case "dolly_in":
      s.scale = 1 + easeOutCubic(p) * 0.3 * k;
      s.translateY = -easeOutCubic(p) * 12 * k;
      break;
    case "dolly_out":
      // Bottoms out at 1.06, not 1.0 — at exactly 1.0 there is no slack left and
      // the trailing translate would pull the backdrop into frame.
      s.scale = 1.36 - easeOutCubic(p) * 0.3 * k;
      s.translateY = easeOutCubic(p) * 12 * k;
      break;

    // Crash zoom: the whole move lands in the first third, then holds.
    case "crash_zoom_in":
      s.scale = 1 + easeOutQuint(Math.min(1, p * 3)) * 0.45 * k;
      break;
    case "crash_zoom_out":
      s.scale = 1.45 - easeOutQuint(Math.min(1, p * 3)) * 0.45 * k;
      break;

    // Dolly zoom (Vertigo): subject holds size while the field of view changes.
    case "dolly_zoom_in": {
      const t = easeInOutCubic(p);
      s.scale = 1 + t * 0.35 * k;
      s.counterScale = 1 / (1 + t * 0.22 * k);
      break;
    }
    case "dolly_zoom_out": {
      const t = easeInOutCubic(p);
      s.scale = 1.35 - t * 0.35 * k;
      s.counterScale = 1 / (1.22 - t * 0.22 * k);
      break;
    }

    // Pan: rotational sweep. Slight scale so the edges never expose.
    case "pan_left":
      s.scale = 1.15;
      s.translateX = (0.5 - easeInOutCubic(p)) * 80 * k;
      break;
    case "pan_right":
      s.scale = 1.15;
      s.translateX = (easeInOutCubic(p) - 0.5) * 80 * k;
      break;

    // Tracking: the camera travels. Linear velocity, distinct from a pan's ease.
    case "tracking_left":
      s.scale = 1.12;
      s.translateX = (0.5 - p) * 90 * k;
      break;
    case "tracking_right":
      s.scale = 1.12;
      s.translateX = (p - 0.5) * 90 * k;
      break;

    // Tilt: vertical rotation.
    case "tilt_up":
      s.scale = 1.15;
      s.translateY = (0.5 - easeInOutCubic(p)) * 70 * k;
      break;
    case "tilt_down":
      s.scale = 1.15;
      s.translateY = (easeInOutCubic(p) - 0.5) * 70 * k;
      break;

    // Crane: vertical travel plus a scale change, so it reads as height not tilt.
    case "crane_up":
      s.scale = 1.1 + easeInOutCubic(p) * 0.1 * k;
      s.translateY = (0.5 - easeInOutCubic(p)) * 80 * k;
      break;
    case "crane_down":
      s.scale = 1.2 - easeInOutCubic(p) * 0.1 * k;
      s.translateY = (easeInOutCubic(p) - 0.5) * 80 * k;
      break;

    // Handheld: seeded jitter, continuous, so it reads as a human holding the camera.
    case "handheld":
      s.scale = 1.14;
      s.translateX = noise(seconds * 3.1, seed) * 14 * k;
      s.translateY = noise(seconds * 2.7, seed + 11) * 11 * k;
      s.rotate = noise(seconds * 1.9, seed + 23) * 0.9 * k;
      break;

    // Steadicam: same idea, far lower frequency. Floating, never shaky.
    case "steadicam":
      s.scale = 1.12;
      s.translateX = noise(seconds * 0.55, seed) * 22 * k;
      s.translateY = noise(seconds * 0.42, seed + 7) * 15 * k;
      break;

    // Whip pan: violent horizontal sweep. The smear comes from real motion blur
    // (see motionBlurFor) rather than a gaussian fake — a gaussian blurs a still
    // frame equally in all directions, which is exactly what reads as "robotic".
    // The sweep has to stay inside the cover scale: screen travel is
    // translateX * scale, and the slack each side is only (scale - 1) / 2 * width.
    // At scale 1.2 a +-310px sweep overran the frame by 150px; 1.45 buys the room.
    case "whip_pan": {
      const t = easeInOutCubic(p);
      s.scale = 1.45;
      s.translateX = (t - 0.5) * 460 * k;
      break;
    }

    // Orbital: circular travel around the subject.
    case "orbital": {
      const a = p * Math.PI * 2;
      s.scale = 1.18;
      s.translateX = Math.sin(a) * 42 * k;
      s.translateY = Math.cos(a) * 18 * k;
      s.rotate = Math.sin(a) * 1.6 * k;
      break;
    }

    // Rack focus: the plane of focus resolves. Blur is the whole point.
    case "rack_focus":
      s.scale = 1.06;
      s.blurPx = (1 - easeOutCubic(Math.min(1, p * 1.6))) * 16 * k;
      break;

    // Dutch angle: canted horizon with a slow settle.
    case "dutch_angle":
      s.scale = 1.18;
      s.rotate = (2.5 + easeInOutCubic(p) * 1.5) * k;
      break;

    // Ken Burns: the historical default. Gentle zoom plus diagonal drift.
    case "ken_burns":
    default:
      s.scale = 1 + p * 0.22 * k;
      s.translateX = -p * 25 * k;
      s.translateY = -p * 15 * k;
      break;
  }

  return s;
}

export interface MotionBlurSpec {
  /** 180 is a film camera's default; higher smears more. */
  shutterAngle: number;
  /** Sub-frame samples composited per rendered frame. Cost scales with this. */
  samples: number;
}

/**
 * Which moves earn real motion blur, and how much.
 *
 * `<CameraMotionBlur>` re-renders its child once per sample at sub-frame times
 * and composites the result, so the smear follows the actual movement. That is
 * the difference between a whip pan that reads as a camera and one that reads as
 * a slideshow wiping — and it is the single most-cited reason edits look worse
 * than a CapCut cut.
 *
 * It is genuinely expensive (cost multiplies by `samples`), so it is reserved for
 * the fast moves where the absence is obvious. Slow moves get nothing: at
 * ken-burns speed there is no perceptible blur to add, only render time.
 *
 * Returns null when the move should render normally.
 */
export function motionBlurFor(move: CameraMove): MotionBlurSpec | null {
  switch (move) {
    case "whip_pan":
      return { shutterAngle: 270, samples: 12 };
    case "crash_zoom_in":
    case "crash_zoom_out":
      return { shutterAngle: 180, samples: 10 };
    case "dolly_zoom_in":
    case "dolly_zoom_out":
      return { shutterAngle: 140, samples: 8 };
    case "orbital":
      return { shutterAngle: 120, samples: 8 };
    default:
      return null;
  }
}

/** CSS transform for the outer layer. */
export function cameraTransform(s: CameraState): string {
  return [
    "scale(" + s.scale.toFixed(4) + ")",
    "translate(" + s.translateX.toFixed(2) + "px, " + s.translateY.toFixed(2) + "px)",
    "rotate(" + s.rotate.toFixed(3) + "deg)",
  ].join(" ");
}

/** CSS filter for the outer layer; empty string when no blur is in play. */
export function cameraFilter(s: CameraState): string {
  return s.blurPx > 0.01 ? "blur(" + s.blurPx.toFixed(2) + "px)" : "";
}
