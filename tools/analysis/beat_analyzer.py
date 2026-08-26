"""Beat-grid analysis — tempo, downbeats, drum events, energy narrative.

Cutting to the beat is the last of the four things a CapCut-style edit stacks on
one cut (motion match, speed ramp, motion blur, and the beat). A capable analysis
engine for this already shipped in the repo at
``.agents/skills/music-to-video/scripts/analyze-beatgrid.py`` — beat grid,
downbeats, metrical position, kick/snare/hihat classification, riser and
crash-impact detection, and an energy narrative — but it lived inside a
HyperFrames skill folder where nothing in the registry could see it, so no
pipeline could reach it. This is the same stranding that kept the SFX library out
of the Remotion and FFmpeg paths.

This tool makes it a first-class, auto-discovered capability. It shells the
existing script rather than reimplementing it: the analysis is the valuable part
and it is already correct.

Depends on librosa + soundfile, which are heavy (numba/scipy). The tool reports
UNAVAILABLE with install instructions when they are absent rather than failing at
call time — that is what the provider menu is for.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Optional

from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolStatus,
    ToolTier,
)

# Repository root: tools/analysis/beat_analyzer.py -> parents[2]
_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_SCRIPT = (
    _PROJECT_ROOT
    / ".agents" / "skills" / "music-to-video" / "scripts" / "analyze-beatgrid.py"
)

_REQUIRED_MODULES = ("librosa", "soundfile", "numpy")


def _missing_modules() -> list[str]:
    return [m for m in _REQUIRED_MODULES if importlib.util.find_spec(m) is None]


class BeatAnalyzer(BaseTool):
    name = "beat_analyzer"
    version = "0.1.0"
    tier = ToolTier.SOURCE
    capability = "analysis"
    provider = "librosa"
    stability = ToolStability.EXPERIMENTAL
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.LOCAL

    dependencies = ["python:librosa", "python:soundfile", "cmd:ffmpeg"]
    install_instructions = (
        "make install-audio  (or: pip install -r requirements-audio.txt). Pulls "
        "numba/scipy, a few hundred MB. FFmpeg must also be on PATH. Unlocks "
        "beat-synced cutting: tempo, beat grid, downbeats, kick/snare/hihat "
        "events, risers and crash impacts."
    )

    agent_skills = ["music"]

    capabilities = ["beat_grid", "downbeat_detection", "drum_events", "energy_phases"]
    supports = {
        "local_offline": True,
        "free": True,
        "deterministic": True,
    }
    best_for = [
        "snapping cut points to the beat instead of to round numbers",
        "landing a hero moment on a downbeat or a crash",
        "timing a riser so it crests on the reveal",
    ]
    not_good_for = [
        "generating music (use music_gen / suno_music)",
        "speech timing — use transcriber for word-level alignment",
    ]

    input_schema = {
        "type": "object",
        "required": ["audio_path"],
        "properties": {
            "audio_path": {
                "type": "string",
                "description": "Music track to analyse (any format FFmpeg can read).",
            },
            "output_path": {
                "type": "string",
                "description": (
                    "Where to write audiomap.json. Defaults to a temp file. Prefer "
                    "'projects/<id>/artifacts/audiomap.json' so the board can see it."
                ),
            },
            "phrase_bars": {
                "type": "integer",
                "minimum": 1,
                "maximum": 16,
                "default": 4,
                "description": "Bars per phrase for the phrase layer.",
            },
        },
    }
    output_schema = {
        "type": "object",
        "properties": {
            "audiomap_path": {"type": "string"},
            "bpm": {"type": "number"},
            "beat_count": {"type": "integer"},
            "downbeat_count": {"type": "integer"},
            "event_count": {"type": "integer"},
            "duration_seconds": {"type": ["number", "null"]},
            "downbeats_sec": {
                "type": "array",
                "items": {"type": "number"},
                "description": "Downbeat times — the strongest cut points in the track.",
            },
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=2, ram_mb=1024, vram_mb=0, disk_mb=50, network_required=False
    )
    side_effects = ["writes audiomap.json to output_path"]
    user_visible_verification = [
        "Check the reported BPM against the track by ear before cutting to it",
        "Confirm hero moments land on downbeats, not merely on beats",
    ]

    def get_status(self) -> ToolStatus:
        if not _SCRIPT.is_file():
            return ToolStatus.UNAVAILABLE
        return ToolStatus.UNAVAILABLE if _missing_modules() else ToolStatus.AVAILABLE

    def estimate_runtime(self, inputs: dict[str, Any]) -> float:
        return 20.0

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        start = time.time()

        missing = _missing_modules()
        if missing:
            return ToolResult(
                success=False,
                error=(
                    f"Missing Python modules: {', '.join(missing)}. "
                    f"{self.install_instructions}"
                ),
            )
        if not _SCRIPT.is_file():
            return ToolResult(success=False, error=f"Analysis script not found: {_SCRIPT}")

        audio_path = Path(inputs["audio_path"])
        if not audio_path.exists():
            return ToolResult(success=False, error=f"Audio not found: {audio_path}")

        out = inputs.get("output_path")
        output_path = (
            Path(out)
            if out
            else Path(tempfile.gettempdir()) / f"audiomap_{audio_path.stem}.json"
        )
        output_path.parent.mkdir(parents=True, exist_ok=True)

        cmd = [
            sys.executable, str(_SCRIPT), str(audio_path),
            "-o", str(output_path),
            "--phrase-bars", str(inputs.get("phrase_bars", 4)),
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        except subprocess.SubprocessError as exc:
            return ToolResult(success=False, error=f"Beat analysis failed: {exc}")

        if proc.returncode != 0:
            tail = (proc.stderr or proc.stdout or "").strip()[-400:]
            return ToolResult(success=False, error=f"Beat analysis failed: {tail}")

        try:
            with open(output_path, encoding="utf-8") as handle:
                audiomap = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            return ToolResult(success=False, error=f"Could not read audiomap: {exc}")

        grid = audiomap.get("grid") or {}
        tempo = audiomap.get("tempo") or {}
        downbeats = grid.get("downbeats_sec") or []

        return ToolResult(
            success=True,
            data={
                "audiomap_path": str(output_path),
                "bpm": tempo.get("bpm"),
                "beat_count": len(grid.get("beats_sec") or grid.get("beats") or []),
                "downbeat_count": len(downbeats),
                "event_count": len(audiomap.get("events") or []),
                "duration_seconds": (audiomap.get("audio") or {}).get("duration_sec"),
                "downbeats_sec": downbeats,
            },
            artifacts=[str(output_path)],
            duration_seconds=round(time.time() - start, 2),
        )
