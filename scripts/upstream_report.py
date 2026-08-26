#!/usr/bin/env python3
"""What changed upstream, and what it would cost you to adopt it.

This fork tracks calesthio/OpenMontage, which is active (448 commits, 64 in one
day at peak). Pulling blindly risks clobbering local customisations; never
pulling means missing new tools, providers and pipelines.

The expensive question is not "what changed upstream" — `git log` answers that.
It is "which of those changes touch files I have customised". This script answers
the second one by intersecting upstream's changed paths with the paths this fork
has modified relative to the merge base, so the risk list stays correct as both
sides move. Nothing is hardcoded.

Read-only: fetches, then reports. It never merges, rebases or checks anything out.

    python scripts/upstream_report.py                 # since the merge base
    python scripts/upstream_report.py --no-fetch      # use the last fetch
    python scripts/upstream_report.py --json          # machine-readable
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections import defaultdict

UPSTREAM_REMOTE = "upstream"
UPSTREAM_BRANCH = "main"

# Paths whose arrival upstream is worth calling out by name, because they are
# capability additions rather than edits — the things worth mining.
INTERESTING_NEW = {
    "tools/": "new tool (auto-discovered by the registry once present)",
    "pipeline_defs/": "new pipeline manifest",
    "skills/pipelines/": "new stage director skill",
    "skills/meta/": "new meta skill",
    "skills/creative/": "new creative skill",
    ".agents/skills/": "new Layer 3 provider knowledge",
    "styles/": "new style playbook",
    "schemas/": "schema change - check compatibility before adopting",
    "remotion-composer/src/components/": "new Remotion scene component",
}


def git(*args: str, check: bool = True) -> str:
    proc = subprocess.run(
        ["git", *args], capture_output=True, text=True, encoding="utf-8", errors="replace"
    )
    if check and proc.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed:\n{proc.stderr.strip()}")
    return proc.stdout.strip()


def classify(path: str) -> str | None:
    for prefix, label in INTERESTING_NEW.items():
        if path.startswith(prefix):
            return label
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-fetch", action="store_true", help="skip the network fetch")
    ap.add_argument("--json", action="store_true", dest="as_json")
    ap.add_argument(
        "--ref",
        default=f"{UPSTREAM_REMOTE}/{UPSTREAM_BRANCH}",
        help="compare against this ref instead of upstream/main (a tag, or "
             "upstream/main~50 to see what a batch of updates would look like)",
    )
    args = ap.parse_args()

    remotes = git("remote").splitlines()
    if UPSTREAM_REMOTE not in remotes:
        raise SystemExit(
            f"No '{UPSTREAM_REMOTE}' remote. Add it with:\n"
            f"  git remote add {UPSTREAM_REMOTE} https://github.com/calesthio/OpenMontage.git"
        )

    if not args.no_fetch:
        subprocess.run(["git", "fetch", "--quiet", UPSTREAM_REMOTE], check=False)

    ref = args.ref
    head = git("rev-parse", "--abbrev-ref", "HEAD")
    base = git("merge-base", "HEAD", ref)

    behind = git("rev-list", "--count", f"HEAD..{ref}")
    ahead = git("rev-list", "--count", f"{ref}..HEAD")

    # Files upstream changed since we diverged, and files WE changed since then.
    upstream_changed = set(
        filter(None, git("diff", "--name-only", f"{base}..{ref}").splitlines())
    )
    ours_changed = set(
        filter(None, git("diff", "--name-only", f"{base}..HEAD").splitlines())
    )
    contested = sorted(upstream_changed & ours_changed)

    # New upstream files, grouped by what kind of capability they add.
    new_upstream = git(
        "diff", "--name-only", "--diff-filter=A", f"{base}..{ref}"
    ).splitlines()
    additions: dict[str, list[str]] = defaultdict(list)
    for path in filter(None, new_upstream):
        label = classify(path)
        if label:
            additions[label].append(path)

    # How hot is each contested file upstream? More churn => more future pain.
    churn = {
        path: int(git("rev-list", "--count", f"{base}..{ref}", "--", path) or 0)
        for path in contested
    }

    report = {
        "branch": head,
        "upstream": ref,
        "commits_behind": int(behind),
        "commits_ahead": int(ahead),
        "upstream_files_changed": len(upstream_changed),
        "our_files_changed": len(ours_changed),
        "contested": [{"path": p, "upstream_commits": churn[p]} for p in
                      sorted(contested, key=lambda p: -churn[p])],
        "safe_to_adopt": sorted(upstream_changed - ours_changed),
        "new_capabilities": {k: sorted(v) for k, v in additions.items()},
    }

    if args.as_json:
        print(json.dumps(report, indent=2))
        return 0

    print(f"\n  {head}  vs  {ref}")
    print(f"  {behind} commit(s) behind upstream, {ahead} ahead (your customisations)\n")

    if int(behind) == 0:
        print("  Up to date. Nothing to adopt.\n")
        return 0

    print(f"  CONTESTED - upstream changed {len(contested)} file(s) you also customised:")
    if contested:
        for item in report["contested"]:
            print(f"    {item['upstream_commits']:>3} upstream commit(s)  {item['path']}")
        print("    ^ these are where a rebase will ask you to choose. Highest count = most friction.")
    else:
        print("    none - every upstream change is in a file you never touched.")

    print(f"\n  SAFE - {len(report['safe_to_adopt'])} upstream file(s) you never touched.")
    print("    These come across cleanly.")

    if additions:
        print("\n  NEW CAPABILITIES worth mining:")
        for label, paths in sorted(additions.items()):
            print(f"    {label}:")
            for p in paths[:8]:
                print(f"      {p}")
            if len(paths) > 8:
                print(f"      ... and {len(paths) - 8} more")

    print("\n  Nothing was merged. See .claude/commands/sync-upstream.md for how to adopt.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
