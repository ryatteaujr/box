from __future__ import annotations

import time
from pathlib import Path
import threading
import winsound

import pygame


_mixer_lock = threading.Lock()


def play_audio(path: Path, stop_event: threading.Event | None = None) -> None:
    with _mixer_lock:
        if not pygame.mixer.get_init():
            pygame.mixer.init()
        pygame.mixer.music.load(str(path))
        pygame.mixer.music.play()

    while pygame.mixer.music.get_busy():
        if stop_event and stop_event.is_set():
            stop_audio()
            break
        time.sleep(0.1)


def stop_audio() -> None:
    with _mixer_lock:
        if pygame.mixer.get_init():
            pygame.mixer.music.stop()


def play_recording_indicator() -> None:
    winsound.Beep(740, 140)
