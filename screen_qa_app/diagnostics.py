from __future__ import annotations

from datetime import datetime

from config import APP_DIR


LOG_PATH = APP_DIR / "screen_qa_app.log"


def log_event(message: str) -> None:
    timestamp = datetime.now().isoformat(timespec="seconds")
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LOG_PATH.open("a", encoding="utf-8") as log_file:
        log_file.write(f"{timestamp} {message}\n")
