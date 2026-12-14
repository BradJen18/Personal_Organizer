"""Tools available to the Personal Organizer agent.

Google service tools live in this file so the agent has one clear tool module.
OAuth credential handling remains in google_auth.py.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone as dt_timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from googleapiclient.discovery import build
from langchain_core.tools import tool

from google_auth import get_google_credentials


@tool
def get_current_datetime(timezone: str = "local") -> str:
    """Return the current date and time for an IANA timezone."""
    if timezone.casefold() == "local":
        current = datetime.now().astimezone()
    elif timezone.casefold() in {"utc", "etc/utc"}:
        current = datetime.now(dt_timezone.utc)
    else:
        try:
            current = datetime.now(ZoneInfo(timezone))
        except ZoneInfoNotFoundError:
            return (
                f"Unknown timezone '{timezone}'. Use an IANA timezone such as "
                "'America/Denver' or 'UTC'."
            )
    return current.isoformat(timespec="minutes")


@tool
def search_gmail_messages(
    query: str = "in:anywhere newer_than:30d", max_results: int = 10
) -> str:
    """Search Gmail and return sender, subject, date, and message snippets."""
    if max_results < 1 or max_results > 25:
        return "max_results must be between 1 and 25."

    service = build("gmail", "v1", credentials=get_google_credentials())
    response = (
        service.users()
        .messages()
        .list(userId="me", q=query, maxResults=max_results)
        .execute()
    )
    messages = response.get("messages", [])
    if not messages:
        return "No Gmail messages matched the search."

    def header(headers: list[dict[str, str]], name: str) -> str:
        for item in headers:
            if item.get("name", "").casefold() == name.casefold():
                return item.get("value", "")
        return ""

    lines = []
    for item in messages:
        message = (
            service.users()
            .messages()
            .get(
                userId="me",
                id=item["id"],
                format="metadata",
                metadataHeaders=["From", "Subject", "Date"],
            )
            .execute()
        )
        headers = message.get("payload", {}).get("headers", [])
        lines.append(
            f"- {header(headers, 'Date')} | {header(headers, 'From')} | "
            f"{header(headers, 'Subject') or '(no subject)'}\n  "
            f"{message.get('snippet', '')}"
        )
    return "\n".join(lines)


@tool
def get_upcoming_calendar_events(max_results: int = 10) -> str:
    """List upcoming events on the primary calendar for the next 30 days."""
    if max_results < 1 or max_results > 50:
        return "max_results must be between 1 and 50."

    service = build("calendar", "v3", credentials=get_google_credentials())
    now = datetime.now(dt_timezone.utc)
    response = (
        service.events()
        .list(
            calendarId="primary",
            timeMin=now.isoformat(),
            timeMax=(now + timedelta(days=30)).isoformat(),
            maxResults=max_results,
            singleEvents=True,
            orderBy="startTime",
        )
        .execute()
    )

    events = response.get("items", [])
    if not events:
        return "No upcoming calendar events found in the next 30 days."

    lines = []
    for event in events:
        start = event.get("start", {})
        start_value = start.get("dateTime") or start.get("date", "unknown time")
        line = f"- {start_value}: {event.get('summary', '(untitled event)')}"
        if event.get("location"):
            line += f" | Location: {event['location']}"
        lines.append(line)
    return "\n".join(lines)


@tool
def create_calendar_event(
    title: str,
    start_iso: str,
    end_iso: str,
    description: str = "",
    location: str = "",
    timezone_name: str = "America/Denver",
    confirm: str = "NO",
) -> str:
    """Preview or create a Calendar event after explicit confirmation."""
    if not title.strip():
        return "The event title cannot be empty."
    timezone_name = TIMEZONE_ALIASES.get(timezone_name, timezone_name)
    try:
        ZoneInfo(timezone_name)
        start = datetime.fromisoformat(start_iso)
        end = datetime.fromisoformat(end_iso)
    except (ValueError, ZoneInfoNotFoundError) as exc:
        return f"Invalid event date/time or timezone: {exc}"
    if end <= start:
        return "The event end must be after its start."

    preview = (
        f"Calendar event preview: {title} | {start_iso} to {end_iso} "
        f"({timezone_name})"
    )
    if location:
        preview += f" | Location: {location}"
    if confirm.strip().upper() != "YES":
        return preview + "\nReply YES to create it."

    body = {
        "summary": title.strip(),
        "description": description.strip(),
        "location": location.strip(),
        "start": {"dateTime": start.isoformat(), "timeZone": timezone_name},
        "end": {"dateTime": end.isoformat(), "timeZone": timezone_name},
    }
    service = build("calendar", "v3", credentials=get_google_credentials())
    event = service.events().insert(calendarId="primary", body=body).execute()
    return f"Created calendar event: {event.get('summary', title)} ({event.get('htmlLink', 'no link')})"


def _default_task_list_id(service) -> str:
    """Return the user's default Google Tasks list ID."""
    response = service.tasklists().list(maxResults=100).execute()
    lists = response.get("items", [])
    if not lists:
        raise RuntimeError("No Google Tasks list is available for this account.")
    return next(
        (item["id"] for item in lists if item.get("title") == "My Tasks"),
        lists[0]["id"],
    )


@tool
def list_google_tasks(max_results: int = 20) -> str:
    """List incomplete tasks from the default Google Tasks list."""
    if max_results < 1 or max_results > 100:
        return "max_results must be between 1 and 100."

    service = build("tasks", "v1", credentials=get_google_credentials())
    task_list_id = _default_task_list_id(service)
    response = (
        service.tasks()
        .list(tasklist=task_list_id, maxResults=max_results, showCompleted=False)
        .execute()
    )
    tasks = response.get("items", [])
    if not tasks:
        return "No incomplete Google Tasks found."
    return "\n".join(
        f"- {task.get('title', '(untitled task)')}"
        + (f" | Due: {task['due']}" if task.get("due") else "")
        for task in tasks
    )


@tool
def create_google_task(
    title: str,
    notes: str = "",
    due_rfc3339: str = "",
    confirm: str = "NO",
) -> str:
    """Preview or create a Google Task after explicit confirmation."""
    if not title.strip():
        return "The task title cannot be empty."

    preview = f"Google Task preview: {title.strip()}"
    if due_rfc3339:
        preview += f" | Due: {due_rfc3339}"
    if confirm.strip().upper() != "YES":
        return preview + "\nReply YES to create it."

    service = build("tasks", "v1", credentials=get_google_credentials())
    task_list_id = _default_task_list_id(service)
    body = {"title": title.strip()}
    if notes.strip():
        body["notes"] = notes.strip()
    if due_rfc3339.strip():
        body["due"] = due_rfc3339.strip()
    task = service.tasks().insert(tasklist=task_list_id, body=body).execute()
    return f"Created Google Task: {task.get('title', title)}"


# Explicit allow-list passed to LangChain.
TOOLS = [
    get_current_datetime,
    search_gmail_messages,
    get_upcoming_calendar_events,
    create_calendar_event,
    list_google_tasks,
    create_google_task,
]

