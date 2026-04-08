import sys
import os
from pathlib import Path

if getattr(sys, "frozen", False):
    APP_DIR = Path(sys.executable).resolve().parent
else:
    APP_DIR = Path(__file__).resolve().parent

if getattr(sys, "frozen", False):
    local_app_data = Path(os.getenv("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    USER_DATA_DIR = local_app_data / "Box"
else:
    USER_DATA_DIR = APP_DIR

APP_ICON_PATH = APP_DIR / "box_toolbox.ico"
SCREENSHOTS_DIR = USER_DATA_DIR / "screenshots"
AUDIO_DIR = USER_DATA_DIR / "audio"
MEMORY_PATH = USER_DATA_DIR / "session_memory.json"
APP_SETTINGS_PATH = USER_DATA_DIR / "app_settings.json"
DEFAULT_APP_SETTINGS_PATH = APP_DIR / "app_settings.json"
ENV_PATH = USER_DATA_DIR / ".env"
LOG_PATH = USER_DATA_DIR / "screen_qa_app.log"

VISION_MODEL = "gpt-4.1-mini"
FATHER_MULTIMODAL_MODEL = "gpt-5"
TRANSCRIPTION_MODEL = "gpt-4o-mini-transcribe"
TTS_MODEL = "gpt-4o-mini-tts"
VOICE_NAME = "alloy"
TTS_SPEED = 1.25
TTS_INSTRUCTIONS = """Speak with a high, bright, nasal-forward, light head-voice quality.
Use an elastic, rubbery, highly animated tone with elevated energy even at rest.
Keep resonance forward in the nose, upper lip, and hard palate with very little chest weight.
Use tight, focused airflow rather than breathiness.
Exaggerate consonants, especially K, T, P, and B.
Stretch and round vowels with playful micro-inflections inside words.
Use a bouncy, almost musical cadence with quick bursts and short pauses.
Sound earnestly enthusiastic by default.
For excitement, use squeaky upward inflections.
For nervousness, speak slightly faster with tighter pitch.
For sadness, stay high and light, but soften the delivery.
Use occasional sharp, pitched gasps or a brief high staccato laugh only when it fits the text.
Do not make the delivery slow, deep, breathy, flat, or grounded."""

MAX_IMAGE_DIMENSION = 1600
RECENT_TURN_LIMIT = 5
MIC_SAMPLE_RATE = 16000
MIC_CHANNELS = 1
MIN_AUDIO_SECONDS = 0.75
HOTKEY_NAME = "f8"
HOTKEY_DISPLAY_NAME = "F8"
SCREENSHOT_CAPTURE_DELAY_MS = 300
START_HIDDEN_TO_TRAY = False
HIDE_TO_TRAY_DELAY_MS = 700
POP_UP_ON_SEND = False
