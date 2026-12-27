# Workout format — local proposed session handoff

The coach must provide the athlete-local date and one reviewable candidate. The local runner validates it before using it; it must not invent data or write recovery/load values. A stale, incomplete, invalid, or unsafe candidate must not be used for external effects. No automatic watch upload is supported.

Use this JSON envelope for the local runner (synthetic date, not current data):

```json
{
  "date": "2026-12-27",
  "session": {
    "title": "Fictional easy session",
    "type": "easy",
    "duration_min": 30,
    "distance_km": null,
    "intensity": "Comfortable conversational effort",
    "structure": ["30 min easy if you feel well"],
    "purpose": "Illustrative review-only example",
    "rationale": "Synthetic example; not a real recommendation",
    "pushed_to_watch": false
  }
}
```

Session types: `easy`, `long`, `tempo`, `intervals`, `recovery`, `rest`, `race`, `strength`, `cross`. Use real finite numeric minutes and distance (or null distance when not measured), a title, human-readable structure, purpose and rationale. Rest must have zero duration, null distance, no actual workout steps, and false pushed status. Never set pushed status true or suggest a test happened when it did not. Human prose in structure is not an accurate Garmin workout schema; never divide duration evenly among lines and claim the steps are exact. If a supported future dry-run export has structured steps, require explicitly known timing/intensity and check totals; any ambiguity blocks conversion.

Project-only chat users can see a concise, reviewable proposed plan without JSON or a local script. Keep all examples fictional and clearly marked as such.

The review envelope may include optional top-level `steps` only when explicitly structured and valid according to the current runner; use exact positive `duration_sec`, `intensity`, `description` for each step and ensure the durations add up to the session total. Ambiguity means refuse export. `python3 scripts/garmin_push.py --from-file cache/today-session.json --dry-run` is an optional **local export test**, never an upload.
