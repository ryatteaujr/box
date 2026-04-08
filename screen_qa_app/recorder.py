from __future__ import annotations

import queue
import wave
from datetime import datetime
from pathlib import Path

import sounddevice as sd

from config import AUDIO_DIR, MIC_CHANNELS, MIC_SAMPLE_RATE


class VoiceRecorder:
    def __init__(self) -> None:
        self._stream: sd.InputStream | None = None
        self._frames: queue.Queue[bytes] = queue.Queue()
        self._path: Path | None = None

    @property
    def is_recording(self) -> bool:
        return self._stream is not None

    def start(self) -> Path:
        if self._stream is not None:
            raise RuntimeError("Voice recording is already running.")

        AUDIO_DIR.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self._path = AUDIO_DIR / f"question_{timestamp}.wav"
        self._frames = queue.Queue()

        def callback(indata, frames, time_info, status) -> None:
            if status:
                # The UI reports API-level errors; transient audio statuses are kept non-fatal.
                pass
            self._frames.put(bytes(indata))

        self._stream = sd.RawInputStream(
            samplerate=MIC_SAMPLE_RATE,
            channels=MIC_CHANNELS,
            dtype="int16",
            callback=callback,
        )
        self._stream.start()
        return self._path

    def stop(self) -> Path:
        if self._stream is None or self._path is None:
            raise RuntimeError("Voice recording was not running.")

        self._stream.stop()
        self._stream.close()
        self._stream = None

        with wave.open(str(self._path), "wb") as wav_file:
            wav_file.setnchannels(MIC_CHANNELS)
            wav_file.setsampwidth(2)
            wav_file.setframerate(MIC_SAMPLE_RATE)
            while not self._frames.empty():
                wav_file.writeframes(self._frames.get())

        return self._path
