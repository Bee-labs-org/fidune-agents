# Intake forms (content.forms): fidune.form.v1

```json
{"format": "fidune.form.v1", "forms": [
 {"id": "intake", "title": "...", "intro": "Skip any you prefer not to answer.",
  "fields": [
   {"id": "goal", "label": "...", "type": "choice", "required": true, "sensitivity": "normal",
    "options": [{"id": "a", "label": "..."}, {"id": "b", "label": "..."}]},
   {"id": "days", "label": "...", "type": "integer", "required": true, "sensitivity": "normal", "min": 1, "max": 7},
   {"id": "limits", "label": "...", "type": "text", "required": false, "sensitivity": "health", "max_len": 200}]}]}
```

- Types: `text` (`max_len`), `integer` (`min`, `max`), `choice` and `multi_choice` (2 to 12 `options`), `boolean`,
  `date`. Ids are unique; labels are plain text.
- Ask only what the agent uses. Mark health answers `sensitivity: health`; they stay in the person's private space.
- Show it on first open with `ui.components.form: {version: 1, ask_on_open: "intake"}`.
