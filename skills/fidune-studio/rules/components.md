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

- Revision 4: `program_calendar`, `checklist`, `goal_ring`, `habit_streak` and `badge` are built by code from the
  enrollment and recorded progress; `flashcards` and `quiz` are asked for by the model through `ui_show` and checked by
  code (scheduling and answers stay on the iPhone). Any revision 4 name needs `min_catalogue: 4`.
- Always set `ui.fallback: "cards"` so an older app shows cards instead.
- `ui.cards` lists the cards the agent may show: `text`, `checklist`, `plan_week`, `progress_chart`, `meal_plan`,
  `shopping_list`, `creator_case`.
- `accent` is one of `blue`, `green`, `orange`, `pink`, `purple`, `teal`, `indigo`.
