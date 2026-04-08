from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from config import MEMORY_PATH, RECENT_TURN_LIMIT


class SessionMemory:
    def __init__(self, path: Path = MEMORY_PATH, recent_turn_limit: int = RECENT_TURN_LIMIT):
        self.path = path
        self.recent_turn_limit = recent_turn_limit
        self.rolling_summary = ""
        self.turns: list[dict[str, Any]] = []
        self.load_warning = ""
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            return

        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.rolling_summary = str(data.get("rolling_summary", ""))
            self.turns = list(data.get("turns", []))
        except (json.JSONDecodeError, OSError) as exc:
            self.load_warning = f"Memory file could not be loaded and will be replaced on save: {exc}"
            self.rolling_summary = ""
            self.turns = []

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "rolling_summary": self.rolling_summary,
            "turns": self.turns,
        }
        self.path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def clear(self) -> None:
        self.rolling_summary = ""
        self.turns = []
        self.save()

    def add_turn(
        self,
        question: str,
        answer: str,
        screenshot_path: str,
        pointer_metadata: dict[str, Any],
    ) -> None:
        self.turns.append(
            {
                "timestamp": datetime.now().isoformat(timespec="seconds"),
                "question": question,
                "answer": answer,
                "screenshot_path": screenshot_path,
                "pointer_metadata": pointer_metadata,
            }
        )
        self._roll_old_turns()
        self.save()

    def _roll_old_turns(self) -> None:
        while len(self.turns) > self.recent_turn_limit:
            old = self.turns.pop(0)
            summary_line = (
                f"[{old.get('timestamp', 'unknown time')}] "
                f"User asked: {old.get('question', '')} "
                f"Assistant answered: {old.get('answer', '')[:400]}"
            )
            if self.rolling_summary:
                self.rolling_summary += "\n"
            self.rolling_summary += summary_line

    def build_context_block(self) -> str:
        lines = ["Short-term session context:"]
        if self.rolling_summary:
            lines.append("\nRolling summary:")
            lines.append(self.rolling_summary)

        if self.turns:
            lines.append("\nRecent turns:")
            for index, turn in enumerate(self.turns, start=1):
                lines.append(
                    f"{index}. {turn.get('timestamp', '')}\n"
                    f"User: {turn.get('question', '')}\n"
                    f"Assistant: {turn.get('answer', '')}"
                )
        else:
            lines.append("No previous turns in this session.")

        return "\n".join(lines)
