---
description: Check calesthio/OpenMontage for new work, report what is safe to adopt versus what conflicts with our customisations, and guide adoption. Never merges on its own.
argument-hint: [optional: a path or capability to focus on, e.g. "tools" or "pipelines"]
---

Report on upstream changes and how to adopt them. **Never merge, rebase, or check anything
out without explicit approval in this conversation.**

## 1. Get the report

```bash
python scripts/upstream_report.py
```

It fetches `upstream`, then classifies every upstream change against the files this fork has
customised. Three buckets:

- **CONTESTED** — upstream changed a file we also changed. Ranked by upstream commit count:
  the higher the number, the more often this file will fight us on every future sync.
- **SAFE** — upstream changed a file we never touched. These come across cleanly.
- **NEW CAPABILITIES** — files upstream *added*: tools, pipelines, skills, playbooks.
  These are the point of syncing. Almost always free to take.

If `$ARGUMENTS` names an area, filter the report to it and say so.

## 2. Explain what is actually worth taking

Do not just relay filenames. For each item in NEW CAPABILITIES, read enough to say **what it
gives us and whether we want it**:

| Upstream added | How to judge it | Cost to adopt |
|---|---|---|
| `tools/**` | Read its `capability`, `provider`, `best_for`, `install_instructions`. Does it fill a gap in `registry.provider_menu_summary()`? | Usually zero — the registry auto-discovers any `BaseTool` subclass. Drop the file in. |
| `pipeline_defs/*.yaml` | Read `description` and the stage list. Is it a shape we do not already have? | Needs its director skills too (`skills/pipelines/<name>/`). Check they arrived. |
| `skills/**`, `.agents/skills/**` | Pure knowledge — prompting guidance, provider technique. | Zero risk. Take freely. |
| `styles/*.yaml` | A new playbook = a new visual language. | Zero risk. |
| `schemas/**` | **Check carefully.** We added `shot_language`, `coverage`, `speed_ramp` and transition/camera enums. An upstream schema edit can drop them. | Merge by hand; never take wholesale. |
| `remotion-composer/src/**` | We rewrote `Explainer.tsx` (TransitionSeries, camera moves, speed ramp). | Treat as contested even if the report says otherwise for a sibling file. |

## 3. Adoption recipes

Present these; run them only once the user picks.

**Take a single new file or directory** — surgical, no merge, no history rewrite:

```bash
git checkout upstream/main -- tools/video/<new_tool>.py
python -c "from tools.tool_registry import registry; registry.discover(); print(len(registry._tools))"
```

**Take everything, if nothing is contested:**

```bash
git rebase upstream/main        # replays our commits on top of theirs
```

**Take everything when files ARE contested** — same command, but resolve deliberately.
`git rebase --abort` returns you exactly where you were, at any point.

**See what a contested file would actually cost before committing to it:**

```bash
git diff HEAD...upstream/main -- AGENT_GUIDE.md
```

## 4. Know our own edits before resolving a conflict

These are the customisations most likely to be silently lost in a bad resolution. Check the
current shape with `git log --oneline upstream/main..HEAD` and read the commit body; do not
work from this list alone, it will age.

- **Docs we deliberately gutted** — `README.md`, `AGENT_GUIDE.md`, `PROJECT_CONTEXT.md`,
  `docs/ARCHITECTURE.md`. We *removed* their pipeline tables and pointed them at
  `docs/PIPELINES.md`. Upstream keeps editing those tables, so conflicts here look like
  "upstream added lines you deleted". Usually: keep our pointer, and fold any genuinely new
  pipeline into `docs/PIPELINES.md`.
- **`schemas/artifacts/*.json`** — our added fields and enums must survive.
- **`remotion-composer/src/Explainer.tsx`** — `SceneLayer`, the camera/transition/ramp wiring.
- **`tools/video/video_compose.py`** — the hyperframes blocker message and runtime-state split.
- **`tools/video/hyperframes_compose.py`** — indeterminate-vs-definitive probe caching, and the
  measured 15s/90s timeouts. Upstream's 5s/20s values will look like a "fix" — they are not.
- **`skills/meta/reviewer.md`** — the binding slideshow-risk gate.

## 5. After any adoption, verify

Non-negotiable — a clean merge can still be a broken merge:

```bash
python -m pytest tests/ -q                        # baseline: 1919 passed
cd remotion-composer && npx tsc --noEmit -p tsconfig.json   # baseline: 0 errors
python scripts/upstream_report.py --no-fetch      # should now say "up to date"
```

Then confirm our own additions survived:

```bash
python -c "
import json
ed=json.load(open('schemas/artifacts/edit_decisions.schema.json'))
p=ed['properties']['cuts']['items']['properties']
print('shot_language:', 'shot_language' in p, '| speed_ramp:', 'speed_ramp' in p,
      '| transition enum:', len(p['transition_in'].get('enum', [])))
"
```

## Rules

- **Report first, act second.** Present findings and wait. The user decides what to take.
- **Never `git pull`.** It merges without showing what is coming. Fetch, report, then rebase.
- **Prefer surgical `git checkout upstream/main -- <path>`** for new capabilities. It gets the
  value with none of the conflict surface.
- **Never resolve a schema conflict by taking upstream's version wholesale.**
- If the working tree is dirty, say so and stop — adoption on top of uncommitted work is how
  customisations get lost.
