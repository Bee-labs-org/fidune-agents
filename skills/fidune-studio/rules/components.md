# Native components (ui.components)

Components are Fidune's own screens; a package names them with a version and the app fills them with data. A package
never ships a view. The data schemas are `spec/components/` and the list is `spec/catalogue.json` in `fidune-agents`.

| Component | Settings | Needs |
|---|---|---|
| `session_player` | `{version: 1, program: "<id>"}` | `program.read`, `progress.record` |
| `set_logger` | `{version: 1, weight_unit: "kg", weight_step: "2.5", max_weight, max_reps, effort: true}` | `session_player` |
| `rest_timer` | `{version: 1, default_seconds, live_activity}` | `session_player` |
| `today`, `check_in` | `{version: 1}` | `program.read` |
| `progress` | `{version: 1}` | `progress.record` |
| `recipe`, `shopping_list` | `{version: 1}` | `meals.plan` |
| `button`, `choice_chips` | `{version: 1}` | nothing (the model asks for them; code fills them) |
| `form` | `{version: 1, ask_on_open?: "<form id>"}` | `content.forms` |
| `chart` | `{version: 1, series: ["sessions_per_week", "effort_per_week"]}` | `progress.record` |
| `program_calendar`, `checklist` (revision 4) | `{version: 1}` | `program.read` |
| `goal_ring`, `habit_streak`, `badge` (revision 4) | `{version: 1}` | `progress.record` |
| `flashcards`, `quiz`, `poll`, `slider`, `picker`, `stopwatch`, `photo_check_in`, `voice_note`, `challenge`, `drop`, `event`, `reminder_settings` (revision 4) | `{version: 1}` | `min_catalogue: 4` |
| `leaderboard` (revision 4, the agent board) | `{version: 2}` | `min_catalogue: 4`; opt-in only |
| `media_card` / `muscle_diagram` (revision 4) | `{version: 1}` | `content.media` (with rights) / `content.exercises` |
| `stat_tile` | `{version: 1, stats: [up to 4 of "sessions_this_week", "sessions_total", "active_days_streak", "effort_last_week"]}` | `progress.record` |
| `slot_picker` (revision 5) | `{version: 1}` | `tools.booking.session_types`, `min_catalogue: 5`; the app draws the slots, never the model |
| `lesson`, `course_outline` (revision 5) | `{version: 1}` | `content.course`, `min_catalogue: 5` |
| `doc_viewer` (revision 5) | `{version: 1}` | `tools.files` and a `content.media` item of kind `document`, `min_catalogue: 5` |
| `challenge` version 2 (revision 5) | `{version: 2}` | `tools.challenges.experiences` (the Space daily challenges it opens), `min_catalogue: 5` |
| `proposal` (revision 6) | `{version: 1}` | `min_catalogue: 6`; the model asks for it through `ui_show`, code checks it and stamps who made it |

- Revision 4: `program_calendar`, `checklist`, `goal_ring`, `habit_streak` and `badge` are built by code from the
  enrollment and recorded progress; `flashcards` and `quiz` are asked for by the model through `ui_show` and checked by
  code (scheduling and answers stay on the iPhone). Any revision 4 name needs `min_catalogue: 4`.
- Revision 5 (package schema revision 3): a course is `content.course {modules: [{title, lessons: [ids]}],
  lessons: [{id, title, body_md?, file?}]}`, every lesson in one module, plain text without links or markup, each
  body at most 3500 bytes; a document is a `content.media` item of kind `document` (a PDF, with rights).
  `content.course` and the `booking` tool are open (their review gates opened 2026-12-22): use them when the creator
  asks for a course or for sessions people can book. Booking draws only on the session types and weekly hours the
  creator sets in the Fidune portal's Booking page or the app's Creator > Schedule; never write times, slots or prices
  yourself. The other tools (`files`, `challenges`, `drops`, `events`, `reminders`) and `jobs` (fitness and nutrition
  only) are accepted in a draft, but `submit` refuses each until its review gate opens, so leave them out unless the
  creator asks.
- Revision 6 (package schema revision 5): a `proposal` is a typed plan the person can accept item by item:
  `{title, items: [{title, kind: session|task|meal|reminder, at?, duration_min?}] 1..20, expires_at, material?}`.
  `at` is a date or a local `YYYY-MM-DDTHH:MM`; `expires_at` a UTC time within 90 days. Never write `made_by`,
  `based_on` or an id: code sets them from the package. A proposal made from an older version is shown "out of date".
- Always set `ui.fallback: "cards"` so an older app shows cards instead.
- `ui.cards` lists the cards the agent may show: `text`, `checklist`, `plan_week`, `progress_chart`, `meal_plan`,
  `shopping_list`, `creator_case`.
- `accent` is one of `blue`, `green`, `orange`, `pink`, `purple`, `teal`, `indigo`.
