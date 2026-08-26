#!/usr/bin/env python3
"""Claude Code hook adapter for OpenMontage.

Why this exists
---------------
A production run that dies mid-stage loses everything that was only in the
conversation. `lib/checkpoint.py` has been able to survive that since day one —
atomic writes, `history/` archiving, `metadata.partial_progress` with
`completed_scene_ids` — but resume was written as prose in
`skills/meta/checkpoint-protocol.md`, and the agent that was supposed to follow
it is the thing that dies. Nothing at runtime ever called it.

Hooks run in the harness, not in the conversation, so they still fire when the
agent is gone. This adapter does three jobs:

  banner   (SessionStart) tell the incoming agent about any unfinished run, and
           nudge memory consolidation when MEMORY.md grows past its cap.
  guard    (PreToolUse:Read) rewrite oversized image reads to a downscaled copy.
           A single session died with 45.65 MB of contact sheets across 53 reads
           - 94% of a 48.6 MB transcript - while auto-compaction never fired.
           Images stay in context on every later turn, so the cost compounds.
  log      (StopFailure / PreCompact / SessionEnd) append one line to
           .openmontage/session_log.jsonl, so the *next* death leaves evidence.
           The last one ended on a clean end_turn with no error record at all.

No new state format is invented: run state is read through lib/checkpoint.py.

Usage:  python scripts/om_hook.py <banner|guard|log> [--event NAME]
Hook input arrives as JSON on stdin. Never fails loudly - a broken hook must not
be able to block a session.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_LOG_DIR = _PROJECT_ROOT / ".openmontage"
_LOG_PATH = _LOG_DIR / "session_log.jsonl"

# --- Image guard tuning -----------------------------------------------------
# Above this, a read is worth downscaling. Contact sheets in the fatal session
# averaged 826 KB; a 1024px JPEG of the same sheet is roughly 60-80 KB.
_IMAGE_BYTES_LIMIT = 180_000
_MAX_EDGE = 1024
_JPEG_QUALITY = 72
_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
_THUMB_DIR = _LOG_DIR / "review-thumbs"

# --- Memory cleanup nudge ---------------------------------------------------
_MEMORY_INDEX_LINE_CAP = 200
_MEMORY_FILE_CAP = 40


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _read_stdin() -> dict:
    try:
        raw = sys.stdin.read()
        return json.loads(raw) if raw.strip() else {}
    except Exception:
        return {}


def _emit(event: str, **fields) -> None:
    """Emit hookSpecificOutput. Every decision field lives inside it."""
    payload = {"hookSpecificOutput": {"hookEventName": event, **fields}}
    sys.stdout.write(json.dumps(payload))


def _append_log(record: dict) -> None:
    try:
        _LOG_DIR.mkdir(parents=True, exist_ok=True)
        with open(_LOG_PATH, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError:
        pass


# ---------------------------------------------------------------------------
# banner - SessionStart
# ---------------------------------------------------------------------------

def _unfinished_runs() -> list[dict]:
    """Projects with a checkpoint that is in_progress or awaiting_human."""
    try:
        sys.path.insert(0, str(_PROJECT_ROOT))
        from lib.paths import PROJECTS_DIR  # noqa: PLC0415
    except Exception:
        return []

    runs: list[dict] = []
    try:
        if not Path(PROJECTS_DIR).is_dir():
            return []
        for project in sorted(Path(PROJECTS_DIR).iterdir()):
            if not project.is_dir():
                continue
            newest = None
            for cp_path in project.glob("checkpoint_*.json"):
                try:
                    with open(cp_path, encoding="utf-8") as handle:
                        cp = json.load(handle)
                except Exception:
                    continue
                if cp.get("status") not in ("in_progress", "awaiting_human"):
                    continue
                mtime = cp_path.stat().st_mtime
                if newest is None or mtime > newest[0]:
                    newest = (mtime, cp)
            if newest is None:
                continue
            mtime, cp = newest
            partial = (cp.get("metadata") or {}).get("partial_progress") or {}
            runs.append({
                "project_id": cp.get("project_id", project.name),
                "pipeline": cp.get("pipeline_type"),
                "stage": cp.get("stage"),
                "status": cp.get("status"),
                "done_units": len(partial.get("completed_scene_ids") or []),
                "idle_minutes": int((time.time() - mtime) / 60),
            })
    except Exception:
        return []
    return runs


def _memory_nudge() -> str | None:
    """Warn when the per-session memory index has outgrown its cap."""
    # Claude Code slugs the project path by replacing each of : \ / and space
    # with a dash, so "C:\Upendra\fun projects\x" -> "C--Upendra-fun-projects-x".
    slug = re.sub(r"[:\\/ ]", "-", str(_PROJECT_ROOT))
    candidates = [Path.home() / ".claude" / "projects" / slug / "memory"]
    for memory_dir in candidates:
        index = memory_dir / "MEMORY.md"
        if not index.is_file():
            continue
        try:
            lines = len(index.read_text(encoding="utf-8").splitlines())
            files = len(list(memory_dir.glob("*.md"))) - 1
        except OSError:
            return None
        if lines > _MEMORY_INDEX_LINE_CAP or files > _MEMORY_FILE_CAP:
            return (
                f"Memory index is large ({lines} lines / {files} memory files). "
                f"Run /consolidate-memory to merge overlapping entries before adding more."
            )
        return None
    return None


def cmd_banner(_data: dict) -> None:
    parts: list[str] = []

    runs = _unfinished_runs()
    if runs:
        lines = ["UNFINISHED OPENMONTAGE RUN(S) ON DISK - resume rather than restarting:"]
        for run in runs:
            done = f", {run['done_units']} unit(s) done" if run["done_units"] else ""
            lines.append(
                f"  - {run['project_id']} [{run['pipeline'] or 'unknown pipeline'}] "
                f"stage={run['stage']} status={run['status']}{done}, "
                f"idle {run['idle_minutes']} min"
            )
        lines.append(
            "  Resume per skills/meta/checkpoint-protocol.md: call "
            "lib.checkpoint.get_next_stage(), read the checkpoint, and skip sub-tasks "
            "already listed in metadata.partial_progress.completed_scene_ids."
        )
        parts.append("\n".join(lines))

    nudge = _memory_nudge()
    if nudge:
        parts.append(nudge)

    if parts:
        _emit("SessionStart", additionalContext="\n\n".join(parts))


# ---------------------------------------------------------------------------
# guard - PreToolUse:Read
# ---------------------------------------------------------------------------

def _downscale(path: Path) -> Path | None:
    """Write a downscaled copy and return it, or None if we cannot."""
    try:
        from PIL import Image  # noqa: PLC0415
    except ImportError:
        return None
    try:
        _THUMB_DIR.mkdir(parents=True, exist_ok=True)
        stat = path.stat()
        stamp = f"{int(stat.st_mtime)}_{stat.st_size}"
        target = _THUMB_DIR / f"{path.stem}_{stamp}.jpg"
        if target.is_file():
            return target
        with Image.open(path) as image:
            image = image.convert("RGB")
            image.thumbnail((_MAX_EDGE, _MAX_EDGE), Image.LANCZOS)
            image.save(target, "JPEG", quality=_JPEG_QUALITY, optimize=True)
        return target
    except Exception:
        return None


def cmd_guard(data: dict) -> None:
    tool_input = data.get("tool_input") or {}
    raw_path = tool_input.get("file_path")
    if not raw_path:
        return

    path = Path(str(raw_path))
    if path.suffix.lower() not in _IMAGE_SUFFIXES:
        return
    try:
        size = path.stat().st_size
    except OSError:
        return
    if size <= _IMAGE_BYTES_LIMIT:
        return
    # Never rewrite a read of a thumb we already made.
    if _THUMB_DIR.resolve() in path.resolve().parents:
        return

    thumb = _downscale(path)
    if thumb is None:
        _emit(
            "PreToolUse",
            permissionDecision="deny",
            permissionDecisionReason=(
                f"{path.name} is {size // 1024} KB. Full-resolution image reads are what "
                f"exhausted a previous session (45.65 MB across 53 reads). Pillow is not "
                f"available to downscale it automatically - resize to <= {_MAX_EDGE}px "
                f"first, then read the smaller copy."
            ),
        )
        return

    new_size = thumb.stat().st_size
    _emit(
        "PreToolUse",
        permissionDecision="allow",
        updatedInput={**tool_input, "file_path": str(thumb)},
        additionalContext=(
            f"Reading a {_MAX_EDGE}px copy of {path.name} "
            f"({size // 1024} KB -> {new_size // 1024} KB). Full-resolution review images "
            f"stay in context on every later turn; the original is at {path}."
        ),
    )
    _append_log({
        "ts": _now(), "kind": "image_downscaled", "source": str(path),
        "thumb": str(thumb), "from_bytes": size, "to_bytes": new_size,
    })


# ---------------------------------------------------------------------------
# log - StopFailure / PreCompact / PostCompact / SessionEnd
# ---------------------------------------------------------------------------

def cmd_log(data: dict, event: str) -> None:
    record = {
        "ts": _now(),
        "kind": event or data.get("hook_event_name") or "unknown",
        "session_id": data.get("session_id"),
    }
    for key in ("error_type", "error_message", "reason", "notification_type"):
        if data.get(key):
            record[key] = str(data[key])[:500]
    _append_log(record)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["banner", "guard", "log"])
    parser.add_argument("--event", default="")
    args = parser.parse_args()

    data = _read_stdin()
    try:
        if args.command == "banner":
            cmd_banner(data)
        elif args.command == "guard":
            cmd_guard(data)
        else:
            cmd_log(data, args.event)
    except Exception:
        # A hook must never be the reason a session cannot start.
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
