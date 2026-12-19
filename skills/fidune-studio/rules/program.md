# Programs (Core): fidune.program.v1

```json
{"format": "fidune.program.v1", "id": "<same as the manifest's program id>", "version": "1.0.0",
 "title": "...", "summary": "...", "sessions_per_week": 3,
 "check_in": ["How hard did this week feel, from 1 to 10?", "Did anything hurt? Where?"],
 "weeks": [
  {"week": 1, "focus": "One short sentence.", "sessions": [
    {"id": "w1-a", "title": "...", "exercises": [
      {"exercise": "<library id>", "minutes": 5},
      {"exercise": "<library id>", "sets": 2, "reps": "8-10", "rest_seconds": 60},
      {"exercise": "<library id>", "sets": 3, "reps": "30 seconds each side", "rest_seconds": 20}]}]}]}
```

- Weeks are numbered 1..n in order; session ids are unique across the program (`w<week>-<letter>`).
- Each item is timed (`minutes`) or sets: `sets` (≤ 20) with `reps` as text the app reads: a number or range,
  optionally ` seconds` for a timed set, optionally ` each side` / ` each leg` / ` each arm`
  ("8-10", "60 seconds", "20-30 seconds each side"). `rest_seconds` (≤ 600) runs the rest timer.
- Build up gradually and give a lighter or repeat option; the agent may suggest repeating a week, never skipping.
- The library (`content/exercises.json`, `fidune.exercises.v1`): `{id, name, equipment, cues, alternatives: [ids]}`.
  Cues are one or two short sentences of form; every move should have an easier alternative.
- Keep session lines short: the day's session must fit the on-device step budget (studio-free.md).
