from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from config import APP_SETTINGS_PATH, DEFAULT_APP_SETTINGS_PATH, VISION_MODEL


@dataclass
class AppSettingsData:
    llm_model: str = VISION_MODEL
    personality: str = "Helpful, concise, practical, and fast."
    instructions: str = ""
    knowledge_set: str = ""
    about_bio: str = "Add your short bio here."
    support_message: str = "Support development by sending Bitcoin or other crypto."
    bitcoin_address: str = ""
    token_wallets: str = ""


class AppSettings:
    def __init__(self, path: Path = APP_SETTINGS_PATH):
        self.path = path
        self.default_path = DEFAULT_APP_SETTINGS_PATH
        self.data = AppSettingsData()
        self.load_warning = ""
        self.load()

    def load(self) -> None:
        source_path = self.path
        if not source_path.exists() and self.default_path.exists():
            source_path = self.default_path
        if not source_path.exists():
            return
        try:
            raw = json.loads(source_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            self.load_warning = f"Settings could not be loaded and defaults will be used: {exc}"
            return

        for field_name in asdict(self.data):
            value = raw.get(field_name)
            if isinstance(value, str):
                setattr(self.data, field_name, value)

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(asdict(self.data), indent=2), encoding="utf-8")

    def update(self, **kwargs: str) -> None:
        for key, value in kwargs.items():
            if hasattr(self.data, key):
                setattr(self.data, key, value)
        self.save()

    def to_prompt_overrides(self) -> dict[str, str]:
        return {
            "llm_model": self.data.llm_model.strip(),
            "personality": self.data.personality.strip(),
            "instructions": self.data.instructions.strip(),
            "knowledge_set": self.data.knowledge_set.strip(),
        }
