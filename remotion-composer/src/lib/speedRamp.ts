/**
 * Velocity curves — speed ramping.
 *
 * A speed ramp is the other half of what makes a CapCut-style cut land: the shot
 * slows into the beat and snaps out of it. The repo already had a constant
 * `speed` field on cuts, which is a speed *change*, not a ramp.
 *
 * Ramping video in Remotion is not simply an animated `playbackRate`. Remotion
 * renders each frame independently, so an interpolated playbackRate makes every
 * frame seek as though the video had been playing at that rate the whole time —
 * the accumulated offset is wrong and the result stutters. The documented fix is
 * to accumulate the rate over all previous frames and seek with `trimBefore`,
 * holding playbackRate constant within each individual frame.
 * See https://www.remotion.dev/docs/miscellaneous/snippets/accelerated-video
 */

/** One point on the velocity curve. */
export interface SpeedPoint {
  /** Position within the shot, 0 to 1. */
  at: number;
  /** Playback rate at that point. 1 is normal, 0.4 is slow motion, 2 is double. */
  speed: number;
}

export type SpeedRamp = SpeedPoint[];

/** Below this the accumulation gets silly and the video effectively freezes. */
const MIN_SPEED = 0.05;
const MAX_SPEED = 8;

const clampSpeed = (v: number) => Math.min(MAX_SPEED, Math.max(MIN_SPEED, v));

/**
 * Speed at a given progress, linearly interpolated between the surrounding
 * points and held flat outside the first and last.
 */
export function speedAt(ramp: SpeedRamp | undefined, progress: number): number {
  if (!ramp || ramp.length === 0) return 1;
  const points = [...ramp].sort((a, b) => a.at - b.at);
  const p = Math.min(1, Math.max(0, progress));

  if (p <= points[0].at) return clampSpeed(points[0].speed);
  const last = points[points.length - 1];
  if (p >= last.at) return clampSpeed(last.speed);

  for (let i = 0; i < points.length - 1; i++) {
    const a = points[i];
    const b = points[i + 1];
    if (p >= a.at && p <= b.at) {
      const span = b.at - a.at;
      const t = span <= 0 ? 0 : (p - a.at) / span;
      return clampSpeed(a.speed + (b.speed - a.speed) * t);
    }
  }
  return clampSpeed(last.speed);
}

/**
 * How far into the source we are at `frame`, in source frames.
 *
 * This is the accumulation Remotion's accelerated-video snippet describes: sum
 * the rate over every frame up to this one. It is O(frame) per frame, which is
 * fine at video lengths and is what keeps the result idempotent — every frame
 * computes the same answer regardless of render order.
 */
export function remapFrame(
  ramp: SpeedRamp | undefined,
  frame: number,
  durationInFrames: number,
): number {
  if (!ramp || ramp.length === 0) return frame;
  const span = Math.max(1, durationInFrames);
  let passed = 0;
  for (let i = 0; i <= frame; i++) {
    passed += speedAt(ramp, i / span);
  }
  return passed;
}

/**
 * Remap linear progress through a ramp, for things that are not video — a camera
 * move over a still, say. A still cannot slow down, but the camera moving across
 * it can, and that reads as the same beat.
 *
 * Returns progress in 0..1, normalised so the shot still completes exactly once.
 */
export function remapProgress(
  ramp: SpeedRamp | undefined,
  progress: number,
  steps = 120,
): number {
  if (!ramp || ramp.length === 0) return progress;
  const p = Math.min(1, Math.max(0, progress));
  let acc = 0;
  let atP = 0;
  for (let i = 0; i < steps; i++) {
    const t = i / steps;
    const v = speedAt(ramp, t);
    if (t < p) atP += v;
    acc += v;
  }
  return acc <= 0 ? p : Math.min(1, atP / acc);
}

/** True when the ramp actually does something. */
export function isActiveRamp(ramp: SpeedRamp | undefined): boolean {
  return Boolean(ramp && ramp.length > 0 && ramp.some((pt) => pt.speed !== 1));
}
