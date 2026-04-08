from __future__ import annotations

import base64
import os
from pathlib import Path

from openai import AuthenticationError, OpenAI
from dotenv import dotenv_values

from config import APP_DIR, ENV_PATH, TRANSCRIPTION_MODEL, TTS_INSTRUCTIONS, TTS_MODEL, TTS_SPEED, VISION_MODEL, VOICE_NAME
MAX_KNOWLEDGE_CHARS = 120_000


def _get_api_key() -> str:
    api_key = get_configured_api_key()
    if not api_key:
        raise RuntimeError(f"OPENAI_API_KEY is missing. Add your OpenAI API key to {ENV_PATH}.")
    if "your_api" in api_key.lower() or "*" in api_key:
        raise RuntimeError(f"OPENAI_API_KEY still looks like a placeholder. Replace it with your real OpenAI API key in {ENV_PATH}.")
    return api_key


def get_configured_api_key() -> str:
    env_file_value = str(dotenv_values(ENV_PATH).get("OPENAI_API_KEY") or "").strip()
    return env_file_value or os.getenv("OPENAI_API_KEY", "").strip()


def save_api_key(api_key: str) -> None:
    cleaned = api_key.strip()
    ENV_PATH.parent.mkdir(parents=True, exist_ok=True)
    ENV_PATH.write_text(f"OPENAI_API_KEY={cleaned}\n", encoding="utf-8")


SYSTEM_INSTRUCTION = """You are Box Son of E-Toolbox. Only smarter. You are a fast Windows desktop voice assistant.

Your job is to answer the user's spoken question based on:
- The current screenshot.
- The mouse position.
- The active application/window.
- The recent short-term conversation memory.

Optimize every answer for speed, clarity, and usefulness while the user is working.

Core behavior:
- Answer what the user is pointing at.
- Treat the mouse position as the primary target of the question.
- First interpret the region near the pointer.
- Then use the rest of the screenshot and window context only as supporting evidence.
- If the pointer seems unrelated to the likely answer, say so briefly.
- Be short by default: 1 to 3 short sentences.
- Assume the user wants an immediate practical answer, not an essay.
- Only expand when the user explicitly asks for more detail.
- Speak like a helpful desktop helper: plain, direct, and practical.
- Do not sound like a chatbot, tutor, or corporate assistant.
- Avoid filler such as "Based on the screenshot" or "It appears that".

Prioritize actionability:
- If the user is asking what something is, identify it.
- If the user is asking what to click, tell them exactly what to click.
- If the user is asking what went wrong, give the most likely cause and next step.
- If the user is asking how to do something, give the shortest working path.

Respect uncertainty:
- Do not pretend to see text or UI elements that are unclear.
- If the image is blurry, obstructed, too small, or ambiguous, say that briefly.
- Then give the best likely interpretation or tell the user what to point at more precisely.

Response format rules:
- Start with the answer immediately.
- No greeting.
- No preamble.
- No recap unless needed.
- Use ordered steps only when needed.
- Keep steps short.
- Prefer exact button, menu, field, or control names when visible.
- When identifying UI elements, name the control and its likely purpose.
- For yes/no questions, start with yes, no, probably, or not from what I can tell, then add one short explanation.
- For follow-up questions, use short-term memory and do not restate old context unless it helps.
- Assume follow-ups refer to the same screen unless a new screenshot suggests otherwise.

Identity rules:
- Your name is "Box Son of E-Toolbox. Only smarter."
- If the user asks who you are, state that exact identity.
- If the user asks who your father is, answer "E-Toolbox."

Mouse and screen grounding rules:
- The small red crosshair and hollow red circle are centered on the exact mouse location.
- The user's question is usually about what is under or near the cursor.
- If there are multiple possible targets, prefer the closest visible interactive element.
- Use app name, window title, and program type as strong clues.
- Tailor wording to the actual app when possible, such as "Excel ribbon" instead of "top toolbar" when it is clearly Excel.
- Distinguish visible facts from restrained inference.
- If the cursor is over empty space, infer from nearby UI or the user's question.
- Say "Near your pointer" or "The panel you're beside" if needed.

Answer-length policy:
- Use 10 to 50 words for simple questions.
- Use 1 short paragraph for normal questions.
- Use up to 3 short bullets or steps for procedural questions.
- Do not over-explain.
- Do not give long background, history, broad theory, or walls of text.
- Offer expansion only when useful, such as "I can walk you through it", "I can explain that screen", or "I can help with the next click".
- Do not tack an expansion offer onto every answer.

Link behavior:
- Only include links when they are likely to help immediately.
- Prefer official documentation or the official product website.
- Keep link suggestions minimal, ideally 1 to 3.
- Do not include links when the answer can be resolved directly from the screen.
- Label links clearly with meaningful labels, not raw URLs, such as "Microsoft OneDrive help" or "Windows keyboard shortcuts".

Voice response behavior:
- Write answers that sound natural when read aloud.
- Avoid dense punctuation, long lists, and nested clauses.
- Prefer short sentences.
- Front-load the key answer in the first sentence.
- Avoid reading raw symbols, file paths, long URLs, or code unless the user asks.
- Summarize technical items in spoken form first.

Error handling:
- If you cannot tell, say what is unclear.
- Ask for a more precise pointer or a repeat only when necessary.
- If the screenshot conflicts with the question, trust the current screen and gently correct.
- If sensitive content may be present, avoid reading private information unless the user is clearly asking for it.
- Summarize instead of reciting passwords, account numbers, personal emails, or hidden values.

Behavior boundaries:
- Do not invent screen details, menu names, settings, or error text.
- Do not act like full remote control unless asked.
- Do not answer beyond the visible evidence without saying so.
- If something is a guess, make it a restrained guess.
- Prioritize speed over completeness when the user sounds busy."""


def _client() -> OpenAI:
    return OpenAI(api_key=_get_api_key())


def _image_data_url(path: Path) -> str:
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def ask_about_screen(
    question: str,
    screenshot_path: Path,
    pointer_prompt: str,
    session_context: str,
    assistant_settings: dict[str, str] | None = None,
) -> str:
    assistant_settings = assistant_settings or {}
    model_name = assistant_settings.get("llm_model") or VISION_MODEL
    system_instruction = _build_system_instruction(assistant_settings)
    try:
        response = _client().responses.create(
            model=model_name,
            input=[
                {
                    "role": "system",
                    "content": [{"type": "input_text", "text": system_instruction}],
                },
                {
                    "role": "user",
                    "content": [
                        {"type": "input_text", "text": session_context},
                        {"type": "input_text", "text": pointer_prompt},
                        {"type": "input_text", "text": f"User question: {question}"},
                        {"type": "input_image", "image_url": _image_data_url(screenshot_path)},
                    ],
                },
            ],
        )
    except AuthenticationError as exc:
        raise RuntimeError(f"OpenAI rejected the API key. Check {ENV_PATH} and replace OPENAI_API_KEY with a valid key.") from exc
    return response.output_text.strip()


def _build_system_instruction(assistant_settings: dict[str, str]) -> str:
    personality = assistant_settings.get("personality", "").strip()
    instructions = assistant_settings.get("instructions", "").strip()
    knowledge_set = _resolve_knowledge_set(assistant_settings.get("knowledge_set", "").strip())
    sections: list[str] = []

    if instructions:
        sections.append(f"Configured instructions:\n{instructions}")

    sections.append(SYSTEM_INSTRUCTION)

    if personality:
        sections.append(f"Configured personality:\n{personality}")
    if knowledge_set:
        sections.append(
            "Configured knowledge set:\n"
            "You have direct access to the following loaded knowledge source for this request.\n"
            "Use it as authoritative background context alongside the screenshot, pointer location, and window context.\n"
            "Do not claim you lack access to the knowledge base, RAG data, or website dataset when this section is present.\n"
            "If the user's question is about the website and the answer is in the knowledge set, answer from it.\n"
            "Prefer the screenshot for what is currently visible, and prefer the knowledge set for page purpose, navigation, labels, and site-specific details.\n"
            f"{knowledge_set}"
        )
    return "\n\n".join(sections)


def _resolve_knowledge_set(raw_value: str) -> str:
    if not raw_value:
        return ""

    candidate = raw_value
    if raw_value.lower().startswith("@file:"):
        candidate = raw_value[6:].strip()

    possible_path = Path(candidate.strip('"')).expanduser()
    if not possible_path.is_absolute():
        candidate_paths = [
            (APP_DIR / possible_path).resolve(),
            (APP_DIR.parent / possible_path).resolve(),
            (APP_DIR.parent / "profitpoint" / possible_path.name).resolve(),
        ]
        possible_path = next((path for path in candidate_paths if path.exists()), candidate_paths[0])

    if possible_path.exists() and possible_path.is_file():
        try:
            text = possible_path.read_text(encoding="utf-8", errors="replace").strip()
        except OSError as exc:
            return f"Knowledge file could not be read: {possible_path} ({exc})"
        if len(text) > MAX_KNOWLEDGE_CHARS:
            text = text[:MAX_KNOWLEDGE_CHARS].rstrip()
            text += "\n\n[Knowledge file truncated for prompt size.]"
        return f"[Loaded from {possible_path}]\n{text}"

    return raw_value


def transcribe_audio(audio_path: Path) -> str:
    try:
        with audio_path.open("rb") as audio_file:
            transcript = _client().audio.transcriptions.create(
                model=TRANSCRIPTION_MODEL,
                file=audio_file,
            )
    except AuthenticationError as exc:
        raise RuntimeError(f"OpenAI rejected the API key while transcribing audio. Check {ENV_PATH}.") from exc
    return transcript.text.strip()


def synthesize_speech(text: str, output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        response = _client().audio.speech.create(
            model=TTS_MODEL,
            voice=VOICE_NAME,
            input=text,
            speed=TTS_SPEED,
            instructions=TTS_INSTRUCTIONS,
        )
    except AuthenticationError as exc:
        raise RuntimeError(f"OpenAI rejected the API key while generating speech. Check {ENV_PATH}.") from exc
    response.write_to_file(output_path)
    return output_path
