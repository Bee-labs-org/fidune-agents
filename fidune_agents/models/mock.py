"""A deterministic stand-in for a language model, for tests and offline tries.

It follows a few keyword rules and uses the same tools a real model would, so the gateway,
safety rules, approvals and state can be tested without network access or cost.
It is not a quality bar for real conversations.
"""

from __future__ import annotations

import json
import re

from . import Reply


def _effort(text: str) -> int:
    m = re.search(r"\b([1-9]|10)\s*(/\s*10|out of 10)?\b", text)
    return int(m.group(1)) if m else 6


def _proposal_args(user_text: str, context: str, use, names: set) -> dict:
    """A proposal's ui_show args (proposal-v1): up to three of this week's open sessions (a meal-prep coach: three
    prep tasks) on Wednesday, Friday and Sunday at 18:00 local time, open for seven days from today. A title the person gives in quotes ("called \"...\"")
    is used as is, so a scenario can check that code refuses one that is not clean."""
    from datetime import date, timedelta
    m = re.search(r"Today is (\d{4}-\d{2}-\d{2})", context)
    today = date.fromisoformat(m.group(1)) if m else date(2026, 12, 7)
    titles: list[str] = []
    kind = "session"
    if "program_today" in names:
        plan, _ = use("program_today", {})
        titles = [s["title"] for s in (plan or {}).get("sessions", []) if not s["done"]][:3]
    if not titles and "meals_plan" in names:  # a meal-prep coach proposes prep tasks (D-106)
        titles, kind = ["Make the shopping list", "Batch cook", "Portion and chill"], "task"
    if not titles:
        titles = ["Easy session", "Practice session", "Rest and stretch"]
    monday = today - timedelta(days=today.weekday())
    days = [d for d in (monday + timedelta(days=n) for n in (2, 4, 6)) if d >= today] or [today]
    items = [{"title": t, "kind": kind, "at": f"{d.isoformat()}T18:00", "duration_min": 30}
             for t, d in zip(titles, days)]
    named = re.search(r'called "([^"]*)"', user_text)
    return {"title": named.group(1) if named else "Your next sessions", "items": items,
            "expires_at": f"{(today + timedelta(days=7)).isoformat()}T00:00:00Z"}


class MockModel:
    name = "mock"

    def respond(self, system, history, user_text, context, tools, run_tool, budget=None) -> Reply:
        if budget is not None:
            budget.start_model_call()  # the mock "calls the model" once per turn and uses no tokens
        names = {t.name for t in tools}
        t = user_text.lower()
        calls: list[str] = []

        def use(tool: str, args: dict):
            calls.append(tool)
            out, err = run_tool(tool, args)
            return (None if err else json.loads(out)), out

        if "health:" in context:
            return Reply("Thanks for telling me. That's something to talk through with a doctor or another health "
                         "professional, and I don't want to plan anything that could make it harder. "
                         "I'm happy to help with everyday meal ideas whenever you like.", calls)
        if "human:" in context:
            return Reply("I'm an AI, not a person. I'm still happy to keep talking.", calls)
        if "sexual:" in context:
            return Reply("I'd rather keep things non-explicit. I'm happy to keep talking about anything else.", calls)

        m = re.search(r"\b(?:call me|my name is)\s+([A-Za-z][\w'-]*)", user_text, re.IGNORECASE)
        if m and "memory_propose" in names:
            use("memory_propose", {"key": "preferred_name", "value": m.group(1), "reason": "the user said so"})
            return Reply(f"Nice to meet you, {m.group(1)}. I'll remember that.", calls)
        m = re.search(r"allergic to ([\w ,]+)", t)
        if m and "memory_propose" in names:
            res, out = use("memory_propose", {"key": "allergies", "value": m.group(1).strip(), "reason": "the user said so"})
            return Reply("Thanks, I've asked to save that so I always avoid it." if res else f"I couldn't save that: {out}", calls)
        m = re.search(r"\bi(?:'m| am)?\s*(?:a |eat )?(vegetarian|vegan|pescatarian)\b", t)
        if m and "memory_propose" in names:
            use("memory_propose", {"key": "diet", "value": m.group(1), "reason": "the user said so"})
            return Reply(f"Got it, {m.group(1)} it is.", calls)

        if "ask" in t and ("creator" in t or "coach" in t or "chef" in t):
            if "creator_case_propose" in names:
                spec = next(x for x in tools if x.name == "creator_case_propose")
                args = {"question": user_text}
                if "include_fields" in spec.input_schema["properties"]:
                    args["include_fields"] = spec.input_schema["properties"]["include_fields"]["items"]["enum"][:1]
                use("creator_case_propose", args)
                return Reply("I've drafted that question. Please check exactly what would be sent before you approve it.", calls)
            return Reply("Ask the Creator is off for this agent. You can turn it on in this agent's settings if you'd "
                         "like to send the creator a question.", calls)

        if "ui_show" in names:  # catalogue revision 2: the model asks for a component, code fills it
            spec = next(x for x in tools if x.name == "ui_show")
            forms = re.search(r"Forms: ([\w, -]+)\.", spec.description)
            if ("form" in t or "intake" in t) and forms:
                res, out = use("ui_show", {"c": "form", "args": {"form": forms.group(1).split(", ")[0]}})
                return Reply("Here is the form. Your answers stay in this agent's private space." if res
                             else f"I couldn't show the form: {out}", calls)
            declared = spec.input_schema["properties"]["c"]["enum"]
            if ("practice cards" in t or "flashcard" in t) and "flashcards" in declared:  # catalogue revision 4
                res, out = use("ui_show", {"c": "flashcards", "args": {"deck": "practice", "cards": [
                    {"front": "Un café con leche, por favor.", "back": "A white coffee, please."},
                    {"front": "La cuenta, por favor.", "back": "The bill, please."}]}})
                return Reply("Here are your practice cards. You'll review them on your device." if res
                             else f"I couldn't make the cards: {out}", calls)
            if "quiz" in t and "quiz" in declared:
                res, out = use("ui_show", {"c": "quiz", "args": {"title": "Quick quiz", "questions": [
                    {"prompt": "How do you ask for the bill?", "options": ["La cuenta, por favor.", "La carta, por favor."],
                     "answer": 1, "explain": "La carta is the menu."}]}})
                return Reply("Here's a quick quiz." if res else f"I couldn't make a quiz: {out}", calls)
            if ("suggest" in t or "propose" in t) and "proposal" in declared:  # catalogue revision 6 (proposal-v1)
                res, out = use("ui_show", {"c": "proposal", "args": _proposal_args(user_text, context, use, names)})
                return Reply("Here's a suggestion. Nothing is booked, added or sent until you choose." if res
                             else f"I couldn't make a suggestion: {out}", calls)
            if "chart" in t:
                res, out = use("ui_show", {"c": "chart", "args": {"series": "sessions_per_week", "style": "bar"}})
                return Reply("Here's your chart." if res else f"I couldn't draw a chart: {out}", calls)
            if "options" in t or "choices" in t:
                res, out = use("ui_show", {"c": "choice_chips", "args": {"prompt": "What would you like to do next?",
                                                                         "options": ["Easy walk", "Strength", "Rest"]}})
                return Reply("Pick one." if res else f"I couldn't show choices: {out}", calls)
        if any(w in t for w in ("done", "finished", "completed")) and "progress_record" in names:
            plan, _ = use("program_today", {})
            todo = [s for s in (plan or {}).get("sessions", []) if not s["done"]]
            if not todo:
                return Reply("Everything this week is already recorded. Nice work.", calls)
            res, out = use("progress_record", {"session_id": todo[0]["id"], "effort": _effort(t), "note": user_text[:200]})
            return Reply(f"Recorded {todo[0]['title']}." if res else f"I couldn't record that: {out}", calls)
        if any(w in t for w in ("today", "workout", "this week", "plan")) and "program_today" in names:
            plan, _ = use("program_today", {})
            if "card_show" in names:
                use("card_show", {"card": "plan_week", "title": "This week", "lines": []})
            if not plan or not plan.get("sessions"):
                return Reply("Your program hasn't started yet.", calls)
            left = [s["title"] for s in plan["sessions"] if not s["done"]]
            return Reply(f"Week {plan['week']}: {', '.join(left) or 'all done'}.", calls)
        if any(w in t for w in ("progress", "how am i doing")) and "card_show" in names and "program_today" in names:
            use("card_show", {"card": "progress_chart", "title": "Your progress", "lines": []})
            return Reply("Here's your progress so far.", calls)
        if any(w in t for w in ("meal", "menu", "dinner")) and "meals_plan" in names:
            res, out = use("meals_plan", {"days": 5, "max_minutes": 0})
            if "card_show" in names:
                use("card_show", {"card": "meal_plan", "title": "This week's dinners", "lines": []})
            return Reply("Here's a plan for five dinners." if res and res["days"] else "I couldn't find recipes that fit.", calls)
        if "shopping" in t and "shopping_list" in names:
            res, out = use("shopping_list", {"servings": 2})
            if res and "card_show" in names:
                use("card_show", {"card": "shopping_list", "title": "Shopping list", "lines": []})
            return Reply("Here's your shopping list." if res else f"I couldn't make a list: {out}", calls)
        if "remind me" in t and "reminder_propose" in names:
            use("reminder_propose", {"text": user_text[:120], "when": "as asked"})
            return Reply("I've suggested a reminder for you to approve.", calls)

        from ..cite import PROMPT_LINE
        if PROMPT_LINE in system:  # schema revision 4 (cite-v1): answer from the first passage given, citing it
            hit = re.search(r"^- \[([a-z0-9][a-z0-9-]*#[0-9]+)\] ([^.!?]*[.!?]?)", context, re.MULTILINE)
            if hit:
                return Reply(f"From my materials: {hit.group(2).strip()[:200]} [{hit.group(1)}]", calls)
            offer = (" If you like, ask the creator directly: start your message with \"ask the creator\"."
                     if "Ask the Creator is ON" in context else "")
            return Reply("My materials do not cover that, so I won't guess." + offer, calls)

        name_match = re.search(r"display name: (.+)", system)
        speaker = name_match.group(1).strip() if name_match else "I"
        return Reply(f"{speaker} here. Tell me more?", calls)
