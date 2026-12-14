"""Desktop dashboard for the Personal Organizer agent."""

from __future__ import annotations

import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from main import build_agent, run_turn
from tools import get_upcoming_calendar_events, list_google_tasks


BACKGROUND = "#111827"
PANEL = "#1f2937"
SURFACE = "#0f172a"
TEXT_COLOR = "#e5e7eb"
MUTED = "#94a3b8"
ACCENT = "#60a5fa"


class PersonalOrganizerApp:
    """Dashboard with chat, quick actions, and live planning context."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Personal Organizer")
        self.root.geometry("1180x760")
        self.root.minsize(900, 600)
        self.agent = None
        self.history: list[dict[str, str]] = []
        self.results: queue.Queue[tuple[str, object]] = queue.Queue()
        self.waiting = False
        self._build_ui()
        self.root.after(100, self._poll_results)
        self._set_status("Connecting to your organizer…")
        threading.Thread(target=self._initialize, daemon=True).start()

    def _build_ui(self) -> None:
        self.root.configure(background=BACKGROUND)
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("TFrame", background=BACKGROUND)
        style.configure("TLabelframe", background=PANEL, foreground=TEXT_COLOR, bordercolor="#374151")
        style.configure("TLabelframe.Label", background=PANEL, foreground=TEXT_COLOR)
        style.configure("TLabel", background=BACKGROUND, foreground=TEXT_COLOR)
        style.configure("Section.TLabel", background=PANEL, foreground=TEXT_COLOR, font=("Segoe UI", 11, "bold"))
        style.configure("TButton", background="#334155", foreground=TEXT_COLOR, bordercolor="#475569")
        style.map("TButton", background=[("active", "#475569"), ("disabled", "#1f2937")])
        style.configure("TEntry", fieldbackground=SURFACE, foreground=TEXT_COLOR, insertcolor=TEXT_COLOR)
        style.configure("TScrollbar", background="#334155", troughcolor=SURFACE, bordercolor=SURFACE)
        style.configure("TSeparator", background="#374151")
        style.configure("Title.TLabel", font=("Segoe UI", 20, "bold"))
        style.configure("Action.TButton", padding=(10, 8))

        header = ttk.Frame(self.root, padding=(22, 18, 22, 10))
        header.pack(fill="x")
        ttk.Label(header, text="Personal Organizer", style="Title.TLabel").pack(side="left")
        self.status = ttk.Label(header, text="Starting…", foreground=MUTED)
        self.status.pack(side="right", pady=(6, 0))

        body = ttk.Frame(self.root, padding=(18, 8, 18, 18))
        body.pack(fill="both", expand=True)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)

        self._build_sidebar(body)
        self._build_chat(body)
        self._build_snapshot(body)

    def _build_sidebar(self, parent: ttk.Frame) -> None:
        panel = ttk.LabelFrame(parent, text="Quick actions", padding=12)
        panel.grid(row=0, column=0, sticky="ns", padx=(0, 12))
        actions = [
            ("Daily briefing", "Give me a briefing of my schedule, tasks, and important emails."),
            ("Plan my day", "Help me plan today using my calendar and incomplete tasks."),
            ("Find email tasks", "Look through recent emails and identify action items."),
            ("Add calendar event", "Help me add an event to my calendar."),
            ("Add a task", "Help me add a task to Google Tasks."),
        ]
        for label, prompt in actions:
            ttk.Button(
                panel,
                text=label,
                style="Action.TButton",
                command=lambda text=prompt: self._use_prompt(text),
            ).pack(fill="x", pady=4)
        ttk.Button(
            panel,
            text="Import document",
            style="Action.TButton",
            command=self._import_document,
        ).pack(fill="x", pady=4)
        ttk.Separator(panel).pack(fill="x", pady=14)
        ttk.Button(panel, text="Refresh overview", command=self._refresh_snapshot).pack(fill="x")
        ttk.Button(panel, text="Clear chat", command=self._clear_chat).pack(fill="x", pady=(8, 0))

    def _build_chat(self, parent: ttk.Frame) -> None:
        panel = ttk.LabelFrame(parent, text="Organizer chat", padding=10)
        panel.grid(row=0, column=1, sticky="nsew", padx=(0, 12))
        panel.columnconfigure(0, weight=1)
        panel.rowconfigure(0, weight=1)
        self.conversation = tk.Text(
            panel, wrap="word", state="disabled", padx=14, pady=14,
            font=("Segoe UI", 11), background=SURFACE, foreground=TEXT_COLOR,
            insertbackground=TEXT_COLOR, relief="flat",
        )
        self.conversation.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(panel, orient="vertical", command=self.conversation.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        self.conversation.configure(yscrollcommand=scroll.set)
        self.conversation.tag_configure("user", foreground=ACCENT, spacing3=8)
        self.conversation.tag_configure("assistant", foreground=TEXT_COLOR, spacing3=8)
        self.conversation.tag_configure("system", foreground=MUTED, spacing3=8)
        composer = ttk.Frame(panel, padding=(0, 10, 0, 0))
        composer.grid(row=1, column=0, columnspan=2, sticky="ew")
        composer.columnconfigure(0, weight=1)
        self.input = ttk.Entry(composer, font=("Segoe UI", 11))
        self.input.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self.input.bind("<Return>", self._send_from_event)
        self.send_button = ttk.Button(composer, text="Send", command=self._send)
        self.send_button.grid(row=0, column=1)
        self._append("Organizer", "Welcome! Ask me to organize your calendar, email, or tasks.", "assistant")

    def _build_snapshot(self, parent: ttk.Frame) -> None:
        panel = ttk.LabelFrame(parent, text="At a glance", padding=10)
        panel.grid(row=0, column=2, sticky="ns")
        self.calendar_text = self._snapshot_box(panel, "Upcoming calendar")
        self.tasks_text = self._snapshot_box(panel, "Open tasks")

    def _snapshot_box(self, parent: ttk.LabelFrame, title: str) -> tk.Text:
        ttk.Label(parent, text=title, style="Section.TLabel").pack(anchor="w", pady=(4, 4))
        text = tk.Text(parent, width=30, height=11, wrap="word", state="disabled",
                       font=("Segoe UI", 9), background=SURFACE, foreground=TEXT_COLOR,
                       insertbackground=TEXT_COLOR, relief="flat",
                       padx=8, pady=8)
        text.pack(fill="x", pady=(0, 14))
        return text

    def _initialize(self) -> None:
        try:
            agent = build_agent()
        except Exception as exc:
            self.results.put(("initialize_error", exc))
            return
        self.results.put(("initialized", agent))
        self._load_snapshot()

    def _load_snapshot(self) -> None:
        try:
            calendar = get_upcoming_calendar_events.invoke(
                {"max_results": 8, "include_ids": False}
            )
            tasks = list_google_tasks.invoke({"max_results": 12, "include_ids": False})
            self.results.put(("snapshot", (calendar, tasks)))
        except Exception as exc:
            self.results.put(("snapshot_error", exc))

    def _refresh_snapshot(self) -> None:
        self._set_status("Refreshing overview…")
        threading.Thread(target=self._load_snapshot, daemon=True).start()

    def _import_document(self) -> None:
        if self.waiting or self.agent is None:
            return
        path = filedialog.askopenfilename(
            parent=self.root,
            title="Choose a planning document",
            filetypes=[
                ("Supported documents", "*.txt *.md *.csv *.pdf *.docx"),
                ("Text and Markdown", "*.txt *.md *.csv"),
                ("PDF", "*.pdf"),
                ("Word document", "*.docx"),
                ("All files", "*.*"),
            ],
        )
        if not path:
            return
        self._set_status("Reading document locally…")
        threading.Thread(
            target=self._read_document,
            args=(Path(path),),
            daemon=True,
        ).start()

    def _read_document(self, path: Path) -> None:
        try:
            suffix = path.suffix.casefold()
            if suffix in {".txt", ".md", ".csv"}:
                text = path.read_text(encoding="utf-8")
            elif suffix == ".pdf":
                from pypdf import PdfReader

                text = "\n".join(page.extract_text() or "" for page in PdfReader(path).pages)
            elif suffix == ".docx":
                from docx import Document

                text = "\n".join(paragraph.text for paragraph in Document(path).paragraphs)
            else:
                raise ValueError("Use a TXT, Markdown, CSV, PDF, or DOCX file.")
            if not text.strip():
                raise ValueError("No readable text was found in that document.")
            if len(text) > 120_000:
                text = text[:120_000] + "\n[Document truncated at 120,000 characters.]"
            self.results.put(("document", (path.name, text)))
        except Exception as exc:
            self.results.put(("document_error", exc))

    def _poll_results(self) -> None:
        try:
            while True:
                event, value = self.results.get_nowait()
                if event == "initialized":
                    self.agent = value
                    self._set_status("Ready")
                    self.input.focus_set()
                elif event == "initialize_error":
                    self._set_status("Setup required")
                    self._append("System", f"Could not start: {value}", "system")
                    messagebox.showerror("Personal Organizer", str(value), parent=self.root)
                elif event == "snapshot":
                    calendar, tasks = value
                    self._set_snapshot(self.calendar_text, calendar)
                    self._set_snapshot(self.tasks_text, tasks)
                    if self.agent is not None:
                        self._set_status("Ready")
                elif event == "snapshot_error":
                    self._set_status("Calendar or Tasks unavailable")
                elif event == "document":
                    filename, text = value
                    self._show_document_preview(filename, text)
                elif event == "document_error":
                    self._set_status("Document import failed")
                    messagebox.showerror("Document import", str(value), parent=self.root)
                elif event == "response":
                    self.waiting = False
                    self._set_controls(True)
                    self._append("Organizer", str(value), "assistant")
                    self._set_status("Ready")
                elif event == "response_error":
                    self.waiting = False
                    self._set_controls(True)
                    self._append("System", f"Request failed: {value}", "system")
                    self._set_status("Ready")
        except queue.Empty:
            pass
        self.root.after(100, self._poll_results)

    def _set_snapshot(self, widget: tk.Text, value: str) -> None:
        widget.configure(state="normal")
        widget.delete("1.0", tk.END)
        widget.insert("1.0", value)
        widget.configure(state="disabled")

    def _show_document_preview(self, filename: str, text: str) -> None:
        self._set_status("Document ready for review")
        window = tk.Toplevel(self.root)
        window.title(f"Review document — {filename}")
        window.geometry("760x560")
        window.transient(self.root)
        window.grab_set()
        ttk.Label(
            window,
            text="The document was parsed locally. Review it before sending it to the agent.",
            wraplength=700,
        ).pack(anchor="w", padx=16, pady=(16, 8))
        preview = tk.Text(
            window, wrap="word", font=("Segoe UI", 10), padx=10, pady=10,
            background="#0f172a", foreground="#e5e7eb", insertbackground="#e5e7eb",
        )
        preview.pack(fill="both", expand=True, padx=16, pady=(0, 12))
        preview.insert("1.0", text)
        preview.configure(state="disabled")
        buttons = ttk.Frame(window, padding=(16, 0, 16, 16))
        buttons.pack(fill="x")
        ttk.Button(buttons, text="Cancel", command=window.destroy).pack(side="right")

        def analyze() -> None:
            window.destroy()
            prompt = (
                f"Review the document '{filename}'. Extract possible calendar events "
                "and actionable tasks. Show a proposed list with titles, dates, "
                "times, descriptions, and due dates. Do not create or delete "
                "anything yet; wait for my approval.\n\n"
                "--- DOCUMENT CONTENT ---\n"
                f"{text}\n"
                "--- END DOCUMENT CONTENT ---"
            )
            self._send_text(prompt)

        ttk.Button(buttons, text="Analyze with agent", command=analyze).pack(
            side="right", padx=(0, 8)
        )

    def _use_prompt(self, prompt: str) -> None:
        if self.waiting or self.agent is None:
            return
        self.input.delete(0, tk.END)
        self.input.insert(0, prompt)
        self._send()

    def _send_from_event(self, _event: tk.Event) -> str:
        self._send()
        return "break"

    def _send(self) -> None:
        if self.agent is None or self.waiting:
            return
        text = self.input.get().strip()
        if not text:
            return
        self.input.delete(0, tk.END)
        self._send_text(text)

    def _send_text(self, text: str) -> None:
        if self.agent is None or self.waiting:
            return
        self._append("You", text, "user")
        self.waiting = True
        self._set_controls(False)
        self._set_status("Thinking…")
        threading.Thread(target=self._run_turn, args=(text,), daemon=True).start()

    def _run_turn(self, text: str) -> None:
        try:
            answer = run_turn(self.agent, text, self.history)
            self.results.put(("response", answer))
        except Exception as exc:
            self.results.put(("response_error", exc))

    def _clear_chat(self) -> None:
        if self.waiting:
            return
        self.history.clear()
        self.conversation.configure(state="normal")
        self.conversation.delete("1.0", tk.END)
        self.conversation.configure(state="disabled")
        self._append("Organizer", "Chat cleared. What would you like to organize?", "assistant")

    def _append(self, speaker: str, message: str, tag: str) -> None:
        self.conversation.configure(state="normal")
        self.conversation.insert(tk.END, f"{speaker}:\n", tag)
        self.conversation.insert(tk.END, f"{message}\n\n", tag)
        self.conversation.configure(state="disabled")
        self.conversation.see(tk.END)

    def _set_controls(self, enabled: bool) -> None:
        state = "normal" if enabled else "disabled"
        self.input.configure(state=state)
        self.send_button.configure(state=state)

    def _set_status(self, text: str) -> None:
        self.status.configure(text=text)


def main() -> None:
    root = tk.Tk()
    PersonalOrganizerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
