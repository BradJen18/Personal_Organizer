"""Command-line entry point for the Personal Organizer agent."""

from __future__ import annotations

import os
import sys

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.messages import BaseMessage

from tools import TOOLS


SYSTEM_PROMPT = """You are Personal Organizer, a careful planning assistant.

Help the user organize tasks, priorities, routines, and schedules through
conversation. Ask a concise clarifying question when important information is
missing. Make assumptions explicit. You may read recent Gmail messages,
upcoming primary-calendar events, and incomplete Google Tasks using the
available tools. You may create or delete Calendar events and Google Tasks, but
only after showing a complete preview and asking the user for explicit
confirmation. Pass confirm='YES' only after the user has clearly approved that
exact preview. Never create or delete anything based only on an implied
request. Deletion is permanent, so repeat that warning before deleting.

Prefer practical, structured answers. For plans, include next actions and
reasonable time estimates when the user provides enough context. Treat
personal information as private and only use information provided in this
conversation.
"""


def build_agent():
    """Build and return the LangChain agent, validating configuration first."""
    load_dotenv()
    api_key = os.getenv("GOOGLE_API_KEY")
    if not api_key:
        raise RuntimeError(
            "Missing GOOGLE_API_KEY. Copy .env.example to .env and add your "
            "Google AI API key before starting the agent."
        )

    return create_agent(
        model="google_genai:gemini-flash-lite-latest",
        tools=TOOLS,
        system_prompt=SYSTEM_PROMPT,
    )


def _message_text(message: BaseMessage) -> str:
    """Extract printable text from a LangChain message content value."""
    content = message.content
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = [item.get("text", "") for item in content if isinstance(item, dict)]
        return "".join(parts).strip()
    return str(content)


def _last_assistant_text(result: dict) -> str:
    """Return the final assistant message from an agent invocation."""
    messages = result.get("messages", [])
    for message in reversed(messages):
        if getattr(message, "type", None) == "ai":
            return _message_text(message)
    return "I wasn't able to produce a response. Please try again."


def run_turn(agent, user_text: str, history: list[dict[str, str]]) -> str:
    """Run one turn while keeping conversation state in memory only."""
    history.append({"role": "user", "content": user_text})
    result = agent.invoke({"messages": history})
    answer = _last_assistant_text(result)
    history.append({"role": "assistant", "content": answer})
    return answer


def main() -> None:
    """Start the interactive Personal Organizer CLI."""
    try:
        agent = build_agent()
    except (RuntimeError, ValueError) as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc

    print("Personal Organizer is ready. Type 'quit' or press Ctrl+C to exit.")
    history: list[dict[str, str]] = []
    while True:
        try:
            user_text = input("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye!")
            return
        if not user_text:
            continue
        if user_text.casefold() in {"quit", "exit", ":q"}:
            print("Goodbye!")
            return
        try:
            print(f"\nOrganizer: {run_turn(agent, user_text, history)}")
        except Exception as exc:  # Keep the CLI alive for recoverable API errors.
            print(f"\nRequest failed: {exc}", file=sys.stderr)


if __name__ == "__main__":
    main()
