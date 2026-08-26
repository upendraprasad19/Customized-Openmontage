# Run Durability

How a production run survives the session that was driving it.

## The failure this addresses

A session doing visual QA on a Reel died mid-run with no error. The transcript was **48.6 MB
across 1,891 records**; **45.65 MB of it (94%) came from 53 `Read` calls on full-resolution
JPEG contact sheets**, averaging 826 KB each. The model's own output — thinking, text, tool
calls — was under 2 MB combined. Auto-compaction **never fired once**. The last record was a
clean `end_turn`; there was no error to find afterwards.

Two things make that fatal rather than annoying:

1. **Images persist.** A read image stays in context on every subsequent turn, so the cost of
   one look compounds across the rest of the run.
2. **Nothing was on disk.** `lib/checkpoint.py` could have made the run resumable since day
   one, but resume was written as prose in `skills/meta/checkpoint-protocol.md` — and the
   agent expected to follow it is the thing that dies.

## What runs now

Hooks execute in the harness, not the conversation, so they still fire when the agent is
gone. `.claude/settings.json` registers five, all calling `scripts/om_hook.py`. Project hooks
are **additive** to user-level ones — nothing you have configured globally is replaced.

| Hook | Matcher | What it does |
|---|---|---|
| `SessionStart` | `startup\|resume\|compact` | Reports any unfinished run — project, pipeline, stage, `completed_scene_ids` count, minutes idle — and nudges `/consolidate-memory` when the memory index outgrows its cap |
| `PreToolUse` | `Read` | Rewrites a read of an image over ~180 KB to a ≤1024px copy via `updatedInput`. Measured 330 KB → 84 KB on a real contact sheet |
| `PreCompact` | `auto\|manual` | Logs that compaction happened. The fatal run recorded **zero** |
| `StopFailure` | all | Logs `error_type` and `error_message`. **This is the record the last death lacked** |
| `SessionEnd` | all | One line. Deliberately trivial — SessionEnd hooks share a 1.5 s budget across all hooks |

Everything lands in `.openmontage/session_log.jsonl` (gitignored). Downscaled copies are
cached in `.openmontage/review-thumbs/` and reused, and a read of a thumb is exempt so there
is no loop.

## What this does and does not buy you

The guard cuts review-image cost by roughly **4×**. Applied to the fatal run, ~45 MB of image
reads would have been ~12 MB — likely survivable, but it is a mitigation, not a guarantee.
The durable part is the other half: when a session does die, `SessionStart` tells the next one
where the run stopped, and `StopFailure` leaves evidence of why.

So the guard is not a licence to stop thinking about context. Still prefer:

- **Measure instead of looking.** Most QA questions have a numeric answer. Sharpness, motion
  direction, edge coverage and colour were all checked with `ffprobe`/PIL against the render
  during this work — no image read needed.
- **One sheet, not one read per frame.** Compose a contact sheet and read it once.
- **Read the smallest thing that answers the question.** A 900px strip settles composition and
  sharpness; a 1800px sheet rarely tells you more.

## Making a run resumable

The hooks only surface what the checkpoint protocol writes. Follow it:

1. `init_project()` at the start, then `python -m backlot open <project-id>`.
2. Write an `in_progress` checkpoint **on entering** each stage.
3. During `assets` and `compose`, refresh `metadata.partial_progress` after each completed
   scene, including `completed_scene_ids`.
4. On resume, call `get_next_stage()`, read the checkpoint, and skip what is already listed.

A run that skips step 2 or 3 is invisible to both the Backlot board and the SessionStart
banner, and dies unrecoverably. See `skills/meta/checkpoint-protocol.md`.

## Reading the log

```bash
python -c "import json;[print(json.loads(l)) for l in open('.openmontage/session_log.jsonl')]"
```

A run that ended badly usually shows one of: a `StopFailure` naming `max_output_tokens` or
`overloaded`; a long gap with no `PreCompact` line (compaction never fired); or a burst of
`image_downscaled` entries, which means the run was image-heavy and worth restructuring.
