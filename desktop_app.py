"""Standalone desktop UI for the Personal Organizer agent.

This uses Tkinter from the Python standard library, so no second UI framework
or web server is required. Model calls run on a worker thread to keep the
window responsive while the agent is thinking.
"""

from __future__ import annotations

import queue
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from main import build_agent, run_turn


class PersonalOrganizerApp:
    """Small desktop chat window backed by the existing agent."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Personal Organizer")
        self.root.geometry("760x640")
        self.root.minsize(560, 460)

        self.agent = None
        self.history: list[dict[str, str]] = []
        self.results: queue.Queue[tuple[str, object]] = queue.Queue()
        self.waiting_for_response = False

        self._build_ui()
        self.root.after(100, self._poll_results)
        self._set_status("Starting agent…")
        threading.Thread(target=self._initialize_agent, daemon=True).start()

    def _build_ui(self) -> None:
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(1, weight=1)

        header = ttk.Frame(self.root, padding=(18, 16, 18, 8))
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(0, weight=1)
        ttk.Label(
            header,
            text="Personal Organizer",
            font=("Segoe UI", 18, "bold"),
        ).grid(row=0, column=0, sticky="w")
        ttk.Label(
            header,
            text="Your private planning workspace",
            foreground="#666666",
        ).grid(row=1, column=0, sticky="w", pady=(2, 0))

        conversation_frame = ttk.Frame(self.root, padding=(18, 8, 18, 8))
        conversation_frame.grid(row=1, column=0, sticky="nsew")
        conversation_frame.columnconfigure(0, weight=1)
        conversation_frame.rowconfigure(0, weight=1)

        self.conversation = tk.Text(
            conversation_frame,
            wrap="word",
            state="disabled",
            padx=14,
            pady=14,
            font=("Segoe UI", 11),
            background="#fbfbfc",
            relief="solid",
            borderwidth=1,
        )
        self.conversation.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(
            conversation_frame, orient="vertical", command=self.conversation.yview
        )
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.conversation.configure(yscrollcommand=scrollbar.set)
        self.conversation.tag_configure("user", foreground="#2457a6", spacing3=8)
        self.conversation.tag_configure("assistant", foreground="#222222", spacing3=8)
        self.conversation.tag_configure("system", foreground="#777777", spacing3=8)

        composer = ttk.Frame(self.root, padding=(18, 8, 18, 6))
        composer.grid(row=2, column=0, sticky="ew")
        composer.columnconfigure(0, weight=1)

        self.input = ttk.Entry(composer, font=("Segoe UI", 11))
        self.input.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self.input.bind("<Return>", self._send_from_event)
        self.send_button = ttk.Button(composer, text="Send", command=self._send)
        self.send_button.grid(row=0, column=1)

        footer = ttk.Frame(self.root, padding=(18, 2, 18, 12))
        footer.grid(row=3, column=0, sticky="ew")
        footer.columnconfigure(0, weight=1)
        self.status = ttk.Label(footer, text="", foreground="#666666")
        self.status.grid(row=0, column=0, sticky="w")
        ttk.Button(footer, text="Clear chat", command=self._clear_chat).grid(
            row=0, column=1, sticky="e"
        )

        self._append_message(
            "Organizer",
            "Welcome! I can help plan tasks, routines, priorities, and schedules.",
            "assistant",
        )

    def _initialize_agent(self) -> None:
        try:
            agent = build_agent()
        except Exception as exc:
            self.results.put(("initialize_error", exc))
        else:
            self.results.put(("initialized", agent))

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
                    self._append_message("System", f"Could not start: {value}", "system")
                    messagebox.showerror("Personal Organizer", str(value), parent=self.root)
                elif event == "response":
                    self.waiting_for_response = False
                    self._set_controls_enabled(True)
                    self._append_message("Organizer", str(value), "assistant")
                    self._set_status("Ready")
                elif event == "response_error":
                    self.waiting_for_response = False
                    self._set_controls_enabled(True)
                    self._append_message("System", f"Request failed: {value}", "system")
                    self._set_status("Ready")
        except queue.Empty:
            pass
        self.root.after(100, self._poll_results)

    def _send_from_event(self, _event: tk.Event) -> str:
        self._send()
        return "break"

    def _send(self) -> None:
        if self.agent is None or self.waiting_for_response:
            return
        user_text = self.input.get().strip()
        if not user_text:
            return
        self.input.delete(0, tk.END)
        self._append_message("You", user_text, "user")
        self.waiting_for_response = True
        self._set_controls_enabled(False)
        self._set_status("Thinking…")
        threading.Thread(target=self._run_turn, args=(user_text,), daemon=True).start()

    def _run_turn(self, user_text: str) -> None:
        try:
            answer = run_turn(self.agent, user_text, self.history)
        except Exception as exc:
            self.results.put(("response_error", exc))
        else:
            self.results.put(("response", answer))

    def _clear_chat(self) -> None:
        if self.waiting_for_response:
            return
        self.history.clear()
        self.conversation.configure(state="normal")
        self.conversation.delete("1.0", tk.END)
        self.conversation.configure(state="disabled")
        self._append_message("Organizer", "Chat cleared. What would you like to organize?", "assistant")

    def _append_message(self, speaker: str, message: str, tag: str) -> None:
        self.conversation.configure(state="normal")
        self.conversation.insert(tk.END, f"{speaker}:\n", tag)
        self.conversation.insert(tk.END, f"{message}\n\n", tag)
        self.conversation.configure(state="disabled")
        self.conversation.see(tk.END)

    def _set_controls_enabled(self, enabled: bool) -> None:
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
