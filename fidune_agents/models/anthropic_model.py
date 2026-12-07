"""Claude through the official Anthropic Python SDK (`pip install anthropic`).

Credentials: run `ant auth login`, or set ANTHROPIC_API_KEY. The client finds either.

Choices, each easy to change:
  * model `claude-opus-5-5` with `effort` from the package (default "medium");
  * server-side refusal fallbacks are on (`fallbacks="default"`), so a declined turn is retried on a
    fallback model inside the same call;
  * the stable part (Fidune rules, creator instructions, knowledge) is the cached system prompt; the
    per-turn context goes in a mid-conversation system message after the user's message, so creator
    text and user text never carry platform authority;
  * the runner keeps its own text-only history across turns, so no thinking blocks are replayed
    between turns; inside one turn the full assistant content is passed back unchanged.
"""

from __future__ import annotations

try:
    import anthropic
except ImportError:  # the SDK is optional: the mock model and the tests run without it
    anthropic = None

from . import MAX_TOOL_ROUNDS, Reply

DEFAULT_MODEL = "claude-opus-5-5"


class ModelError(RuntimeError):
    pass


class AnthropicModel:
    name = "anthropic"

    def __init__(self, model: str = DEFAULT_MODEL, effort: str = "medium", client=None):
        self.model, self.effort = model, effort
        if client is None:
            if anthropic is None:
                raise ModelError("The Claude adapter needs the Anthropic SDK: pip install anthropic")
            client = anthropic.Anthropic()
        self.client = client

    def _request(self, system: str, messages: list, tools: list):
        return self.client.beta.messages.create(
            model=self.model,
            max_tokens=16000,
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            messages=messages,
            tools=tools,
            output_config={"effort": self.effort},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )

    def _create(self, system: str, messages: list, tools: list):
        if anthropic is None:  # only reachable with an injected client (tests)
            return self._request(system, messages, tools)
        try:
            return self._request(system, messages, tools)
        except anthropic.AuthenticationError:
            raise ModelError("No Claude credentials. Run `ant auth login` or set ANTHROPIC_API_KEY.") from None
        except anthropic.RateLimitError:
            raise ModelError("Rate limited by the Claude API after retries. Try again shortly.") from None
        except anthropic.APIStatusError as e:
            raise ModelError(f"Claude API error {e.status_code}: {e.message}") from None
        except anthropic.APIConnectionError:
            raise ModelError("Could not reach the Claude API. Check the network.") from None

    def respond(self, system, history, user_text, context, tools, run_tool) -> Reply:
        api_tools = [{"name": t.name, "description": t.description, "input_schema": t.input_schema, "strict": True}
                     for t in tools]
        messages = [{"role": h["role"], "content": h["text"]} for h in history if h["role"] in ("user", "assistant")]
        messages.append({"role": "user", "content": user_text})
        messages.append({"role": "system", "content": context})
        calls: list[str] = []
        for _ in range(MAX_TOOL_ROUNDS + 1):
            response = self._create(system, messages, api_tools)
            if response.stop_reason == "refusal":
                return Reply("I can't help with that one.", calls, refused=True)
            messages.append({"role": "assistant", "content": response.content})
            tool_uses = [b for b in response.content if b.type == "tool_use"]
            if not tool_uses:
                text = "".join(b.text for b in response.content if b.type == "text").strip()
                return Reply(text, calls)
            if response.stop_reason == "max_tokens":
                return Reply("That reply ran too long; please ask again more briefly.", calls)
            results = []
            for block in tool_uses:
                calls.append(block.name)
                out, is_error = run_tool(block.name, block.input if isinstance(block.input, dict) else {})
                results.append({"type": "tool_result", "tool_use_id": block.id, "content": out, "is_error": is_error})
            messages.append({"role": "user", "content": results})
        return Reply("I stopped after too many steps; please try again.", calls)
