"""Sound-effect library — named transition/accent cue resolution.

Every style playbook in ``styles/`` declares an ``sfx_style``, and
``styles/flat-motion-graphics.yaml`` states "Sound effect on every major
transition" as a hard quality rule. Until this tool there was no
``sound_effects`` capability anywhere in the registry, so that rule could not be
satisfied by any render — a curated cue library shipped inside
``.agents/skills/hyperframes-media/assets/sfx/`` but only HyperFrames could reach
it. Neither the Remotion nor the FFmpeg path could.

This tool makes the bundled cues a first-class, auto-discovered provider and lets
the agent resolve a playbook-level name ("whoosh", "impact", "riser") to a real
file it can place on ``edit_decisions.audio.sfx[]``. Users can extend the set by
dropping files into ``sfx_library/`` (or ``SFX_LIBRARY_DIR``), exactly as
``music_library/`` works for music.
"""

from __future__ import annotations

import json
import os
import subprocess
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

# Repository root: tools/audio/sfx_library.py -> parents[2]
_PROJECT_ROOT = Path(__file__).resolve().parents[2]

# The curated cue set that ships with the repo, with its descriptive manifest.
_BUNDLED_SFX_DIR = (
    _PROJECT_ROOT / ".agents" / "skills" / "hyperframes-media" / "assets" / "sfx"
)

_AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus"}

# Playbook-level vocabulary -> bundled cue id. Playbooks talk about "whooshes"
# and "impacts"; the library stores "whoosh" and "impact-bass-1".
_ALIASES = {
    "transition": "whoosh",
    "swoosh": "whoosh",
    "whoosh-long": "whoosh-cinematic",
    "cinematic-whoosh": "whoosh-cinematic",
    "impact": "impact-bass-1",
    "boom": "impact-bass-1",
    "hit": "impact-bass-1",
    "bass-drop": "impact-bass-2",
    "glitch": "glitch-1",
    "build": "riser",
    "rise": "riser",
    "swell": "riser",
    "tap": "click",
    "tick": "click-soft",
    "select": "click",
    "success": "chime",
    "confirm": "chime",
    "fail": "error",
    "alert": "notification",
    "shimmer": "sparkle",
    "magic": "sparkle",
}


class SFXLibrary(BaseTool):
    name = "sfx_library"
    version = "0.1.0"
    tier = ToolTier.SOURCE
    capability = "sound_effects"
    provider = "local"
    stability = ToolStability.PRODUCTION
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.LOCAL

    dependencies = []  # filesystem only; ffprobe used opportunistically
    install_instructions = (
        "Nothing to install — a curated cue set ships with the repo at "
        "'.agents/skills/hyperframes-media/assets/sfx/'. To extend it, create an "
        "'sfx_library/' folder in the project root and drop audio files in "
        "(.mp3, .wav, .m4a, .flac, .ogg). Free CC0 sources: Freesound, Mixkit, "
        "VideoEditingSFX. Override the location with the SFX_LIBRARY_DIR env var."
    )

    agent_skills = ["sound-effects"]

    capabilities = ["list_sfx_cues", "resolve_sfx_cue"]
    supports = {
        "local_offline": True,
        "free": True,
        "named_cue_resolution": True,
        "user_extensible": True,
        "duration_when_ffprobe_present": True,
    }
    best_for = [
        "a whoosh or impact on every major transition (flat-motion-graphics quality rule)",
        "resolving a playbook sfx_style into concrete files",
        "free, offline, zero-cost accents with no API key",
    ]
    not_good_for = [
        "generating a novel sound from a text description (use elevenlabs sound effects)",
        "background music beds (use music_library / music_gen / pixabay_music)",
    ]

    input_schema = {
        "type": "object",
        "properties": {
            "operation": {
                "type": "string",
                "enum": ["list", "resolve"],
                "default": "list",
                "description": (
                    "'list' returns every available cue; 'resolve' maps the names in "
                    "`cues` to concrete file paths."
                ),
            },
            "cues": {
                "type": "array",
                "items": {"type": "string"},
                "description": (
                    "Cue names to resolve, e.g. ['whoosh', 'impact', 'riser']. "
                    "Aliases are accepted — 'transition' resolves to 'whoosh'."
                ),
            },
            "library_dir": {
                "type": "string",
                "description": (
                    "Optional override for the user cue folder. Defaults to the "
                    "SFX_LIBRARY_DIR env var, then '<project root>/sfx_library'."
                ),
            },
        },
    }
    output_schema = {
        "type": "object",
        "properties": {
            "operation": {"type": "string"},
            "bundled_dir": {"type": "string"},
            "user_dir": {"type": "string"},
            "cue_count": {"type": "integer"},
            "cues": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "path": {"type": "string"},
                        "duration_seconds": {"type": ["number", "null"]},
                        "description": {"type": "string"},
                        "origin": {"type": "string"},
                    },
                },
            },
            "unresolved": {"type": "array", "items": {"type": "string"}},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=1, ram_mb=64, vram_mb=0, disk_mb=0, network_required=False
    )
    side_effects = []  # read-only
    user_visible_verification = [
        "Play the resolved cue and confirm it matches the moment it is placed on",
        "Confirm every major transition in edit_decisions.audio.sfx[] has a cue",
    ]

    # ---- Library resolution ----

    def _user_dir(self, inputs: Optional[dict[str, Any]] = None) -> Path:
        if inputs and inputs.get("library_dir"):
            return Path(inputs["library_dir"]).expanduser().resolve()
        env_dir = os.environ.get("SFX_LIBRARY_DIR")
        if env_dir:
            return Path(env_dir).expanduser().resolve()
        return _PROJECT_ROOT / "sfx_library"

    @staticmethod
    def _load_manifest() -> dict[str, Any]:
        path = _BUNDLED_SFX_DIR / "manifest.json"
        try:
            with open(path, encoding="utf-8") as handle:
                return json.load(handle)
        except (OSError, json.JSONDecodeError):
            return {}

    def _catalog(self, inputs: Optional[dict[str, Any]] = None) -> dict[str, dict[str, Any]]:
        """Bundled cues first; a user file of the same name wins."""
        cues: dict[str, dict[str, Any]] = {}

        manifest = self._load_manifest()
        for name, meta in manifest.items():
            path = _BUNDLED_SFX_DIR / meta.get("file", f"{name}.mp3")
            if path.is_file():
                cues[name] = {
                    "name": name,
                    "path": str(path),
                    "duration_seconds": meta.get("duration"),
                    "description": meta.get("description", ""),
                    "origin": "bundled",
                }

        user_dir = self._user_dir(inputs)
        if user_dir.is_dir():
            for path in sorted(user_dir.iterdir()):
                if path.is_file() and path.suffix.lower() in _AUDIO_EXTENSIONS:
                    cues[path.stem] = {
                        "name": path.stem,
                        "path": str(path),
                        "duration_seconds": self._probe_duration(path),
                        "description": "User-provided cue",
                        "origin": "user",
                    }
        return cues

    @staticmethod
    def _probe_duration(path: Path) -> Optional[float]:
        try:
            out = subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration",
                 "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
                capture_output=True, text=True, timeout=10, check=False,
            ).stdout.strip()
            return round(float(out), 2) if out else None
        except (subprocess.SubprocessError, OSError, ValueError):
            return None

    def _resolve_one(self, name: str, catalog: dict[str, dict[str, Any]]) -> Optional[dict[str, Any]]:
        key = str(name).strip().lower()
        if key in catalog:
            return catalog[key]
        aliased = _ALIASES.get(key)
        if aliased and aliased in catalog:
            return catalog[aliased]
        # Last resort: a unique prefix match ("whoo" -> "whoosh").
        matches = [c for k, c in catalog.items() if k.startswith(key)]
        return matches[0] if len(matches) == 1 else None

    # ---- Status ----

    def get_status(self) -> ToolStatus:
        return ToolStatus.AVAILABLE if self._catalog() else ToolStatus.UNAVAILABLE

    # ---- Execution ----

    def estimate_runtime(self, inputs: dict[str, Any]) -> float:
        return 1.0

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        start = time.time()
        operation = (inputs or {}).get("operation", "list")
        catalog = self._catalog(inputs)

        if operation == "resolve":
            requested = (inputs or {}).get("cues") or []
            if not requested:
                return ToolResult(
                    success=False,
                    error="operation='resolve' requires a non-empty 'cues' list.",
                )
            resolved, unresolved = [], []
            for name in requested:
                found = self._resolve_one(name, catalog)
                (resolved.append(found) if found else unresolved.append(name))
            return ToolResult(
                success=not unresolved,
                error=(
                    None if not unresolved
                    else f"No cue matches: {', '.join(unresolved)}. "
                         f"Available: {', '.join(sorted(catalog))}"
                ),
                data={
                    "operation": "resolve",
                    "bundled_dir": str(_BUNDLED_SFX_DIR),
                    "user_dir": str(self._user_dir(inputs)),
                    "cue_count": len(resolved),
                    "cues": resolved,
                    "unresolved": unresolved,
                },
                duration_seconds=round(time.time() - start, 2),
            )

        return ToolResult(
            success=True,
            data={
                "operation": "list",
                "bundled_dir": str(_BUNDLED_SFX_DIR),
                "user_dir": str(self._user_dir(inputs)),
                "cue_count": len(catalog),
                "cues": [catalog[k] for k in sorted(catalog)],
                "unresolved": [],
            },
            duration_seconds=round(time.time() - start, 2),
        )
