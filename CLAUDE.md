# Alere

Alere is a Tamagotchi-style AI voice companion. A small ESP32 board is the **face, ears and mouth**; Glen's Mac is the **brain**. The board streams mic audio over Wi-Fi, the Mac turns it into a reply, and the board plays the voice back and shows an emotion on its screen.

This is a **learning project** first. Prefer clear, well-commented code and small steps over clever or "production" code. When you introduce a new concept (VAD, quantization, MCP, etc.), explain it briefly in the PR/commit or a code comment.

Full architecture and phases: [docs/plan.md](docs/plan.md).

## Hardware

- **Board:** Waveshare ESP32-S3-Touch-AMOLED-1.8
  - ESP32-S3R8, 8MB PSRAM, 16MB flash, Wi-Fi + BLE 5
  - 1.8" 368x448 AMOLED over QSPI (SH8601 on V1 boards; V2 boards use CO5300 + CST820 touch, so check the label on the back before picking drivers)
  - FT3168 touch (V1), QMI8658 IMU, PCF85063 RTC, AXP2101 PMU
  - ES8311 audio codec with onboard mic and speaker
  - Battery: 3.7V 1000mAh LiPo with PCM on the MX1.25 connector (check polarity). Dev work runs on USB power.
- **Server:** MacBook Pro M6, 16GB unified memory, 12 CPU / 12 GPU cores. Memory is the main budget: keep the whole pipeline (ASR + LLM + TTS) under about 10GB.

## Pipeline (target)

```
board mic -> Wi-Fi -> Silero VAD -> Smart Turn (end of turn) -> ASR (Parakeet / Whisper turbo, MLX)
  -> LLM (local via Ollama, hard asks routed to cloud) -> Kokoro TTS -> audio + emotion tag -> board
```

Every stage streams. Target: **1 to 1.5 s from end of speech to first audio.**

## Repo layout (planned)

```
server/     Python brain: audio in, VAD, turn detection, ASR, LLM, TTS, websocket server
firmware/   ESP-IDF project for the board (audio, Wi-Fi, display/LVGL)
docs/       plan.md and notes
```

## Conventions

- **Python:** use `uv` for everything (`uv init`, `uv add`, `uv run`). Python 3.12 from Homebrew. Never use the macOS system Python (3.9.6) or bare `pip install`.
- **Firmware:** ESP-IDF via the VS Code ESP-IDF extension. Target `esp32s3`. Use PSRAM for audio and frame buffers.
- **Local models:** Ollama for the LLM; MLX for ASR where possible. Note model name, size and quantization in code or config, not hard-coded deep inside functions.
- **Config and secrets:** settings in a config file or env vars. API keys (Claude, DeepSeek) go in `.env`, which is git-ignored. Never commit keys or Wi-Fi passwords.
- **Latency:** log a timestamp per stage (VAD end, ASR done, LLM first token, TTS first audio) so we can measure where time goes.
- **Small steps:** each phase in docs/plan.md should end with something that runs. Don't start the next phase's code until the current one works.
- Use git and commit working states often.
