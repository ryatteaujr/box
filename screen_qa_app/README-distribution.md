# Box Distribution

## What is in this folder

- `Box.exe`
- `househasson-knowledge-base.md`
- `AI Agent Factory.jpg`
- `.env.example`
- `app_settings.json`

## First run

1. Launch `Box.exe`.
2. When prompted, paste your OpenAI API key.
3. Press `F8` to start recording.
4. Press `F8` again to stop and send.

## Notes

- The default knowledge set points to the bundled `househasson-knowledge-base.md`.
- Settings changes clear saved session memory so new behavior starts fresh.
- If Windows asks for microphone permission, allow it.

## Troubleshooting

- If no key prompt appears, create a `.env` file next to `Box.exe` with:
  `OPENAI_API_KEY=your_key_here`
- If audio does not record, check Windows microphone permissions.
