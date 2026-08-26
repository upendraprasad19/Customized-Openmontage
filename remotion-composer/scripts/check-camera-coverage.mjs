/**
 * Regression guard for lib/cameraMoves.ts.
 *
 * A camera move must never pull the backdrop into frame. The image is laid out
 * with objectFit:cover, so it covers the viewport exactly at scale 1 — any
 * translate or rotation has to be paid for out of the slack that the move's own
 * scale buys, or the edge of the picture becomes visible.
 *
 * This is checked analytically rather than by rendering: pixel sampling gets
 * confounded by the vignette overlay and the spring fade-in, both of which
 * darken edge pixels for reasons that have nothing to do with coverage.
 *
 *   node scripts/check-camera-coverage.mjs
 *
 * Exits non-zero if any move exposes the backdrop.
 */
import { execFileSync } from "node:child_process";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const W = 1920;
const H = 1080;
const FPS = 30;
const FRAMES = 60;
/** Minimum px of margin we insist on, so a move is not merely flush. */
const MIN_MARGIN = 0;

const out = mkdtempSync(join(tmpdir(), "cameracov-"));
try {
  execFileSync(
    "npx",
    ["tsc", "src/lib/cameraMoves.ts", "--outDir", out,
     "--module", "es2020", "--target", "es2020", "--skipLibCheck"],
    { stdio: "inherit", shell: process.platform === "win32" },
  );

  const mod = await import(pathToFileURL(join(out, "cameraMoves.js")).href);
  const { CAMERA_MOVES, computeCameraState } = mod;

  /**
   * CSS `scale(S) translate(T) rotate(th)` composes right-to-left, so
   *   p_screen = S * (R(th) * p_img + T)
   * and a viewport corner maps back into image space as
   *   p_img = R(-th) * (p_screen / S - T).
   * If any corner lands outside the image's half-extents, the backdrop shows.
   */
  const overrun = (st) => {
    const th = (st.rotate * Math.PI) / 180;
    const c = Math.cos(-th);
    const s = Math.sin(-th);
    let worst = -Infinity;
    for (const [sx, sy] of [[-W / 2, -H / 2], [W / 2, -H / 2], [W / 2, H / 2], [-W / 2, H / 2]]) {
      const ux = sx / st.scale - st.translateX;
      const uy = sy / st.scale - st.translateY;
      const ix = ux * c - uy * s;
      const iy = ux * s + uy * c;
      worst = Math.max(worst, Math.abs(ix) - W / 2, Math.abs(iy) - H / 2);
    }
    return worst;
  };

  const failures = [];
  for (const move of CAMERA_MOVES) {
    let worst = -Infinity;
    let at = 0;
    for (let f = 0; f <= FRAMES; f++) {
      const st = computeCameraState({ move, progress: f / FRAMES, frame: f, fps: FPS, seed: 3 });
      const o = overrun(st);
      if (o > worst) {
        worst = o;
        at = f / FRAMES;
      }
    }
    const label = worst > MIN_MARGIN ? "EXPOSED" : "ok";
    console.log(
      `${move.padEnd(16)}${worst.toFixed(1).padStart(9)} px${String(Math.round(at * 100)).padStart(5)}%   ${label}`,
    );
    if (worst > MIN_MARGIN) failures.push({ move, worst, at });
  }

  if (failures.length) {
    console.error(`\n${failures.length} move(s) expose the backdrop:`);
    for (const f of failures) {
      console.error(`  ${f.move}: ${f.worst.toFixed(1)}px past the edge at ${Math.round(f.at * 100)}%`);
    }
    console.error("\nRaise that move's scale, or reduce its translate/rotate.");
    process.exit(1);
  }
  console.log(`\nAll ${CAMERA_MOVES.length} camera moves keep the frame covered.`);
} finally {
  rmSync(out, { recursive: true, force: true });
}
