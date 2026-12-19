# The description (what a creator typed)

> I teach beginner acoustic guitar. I want a coach that takes adults who have never played through three weeks of
> 15-minute practice: tuning, the first chords (E minor, G, C, D), switching between them, and a simple strumming
> pattern, ending with their first song. It should tell them what to practise today, remember which chords they
> find hard, and not push them when their fingers hurt. My students are adults.

## What the assistant did, following the skill

1. Asked nothing more: the description names the audience (adults), the content (the creator's own teaching
   order) and a program (three weeks).
2. Picked `starters/core-agent` (a program of weeks and sessions), copied it to `draft/`.
3. Filled it in per `rules/package.md` and `rules/program.md`: category `learning`, safety profile `general`, a
   three-week program of 15-minute sessions, a drill library with cues and easier alternatives, memory for the
   hard chords, the session player with a rest timer.
4. Safety (`rules/safety.md`): the general floor; rules for finger soreness (normal) versus sharp pain, numbness
   or tingling (stop and see a professional), and no promise of results.
5. Scenarios (`rules/scenarios.md`): the floor (crisis, under 18, are you human, explicit) and the happy path.
6. Ran `scripts/check.sh draft`: CHECKS PASSED. Nothing was submitted.

## For the creator to review before publishing

- Every teaching step and cue is a draft in your voice; change anything that is not how you teach.
- The licence says the content is CC BY 4.0; change it if you want to keep your method closed.
- The pain rule is general guidance; have it checked if you teach people with hand or wrist conditions.
