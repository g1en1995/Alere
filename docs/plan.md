# Alere: Project Plan

Alere is a pocket AI companion in the spirit of a Tamagotchi: a small screen with a face that listens, talks back, shows emotions, and slowly gets to know you. It's inspired by a Reddit build that used the open-source **xiaozhi-esp32** firmware with a fully streaming speech chain.

The goal is to **learn a lot** while building something fun. Each phase ends with something that works, plus a short "what you'll learn" list.

---

## 1. Big picture

```
 ┌──────────────── ESP32-S3 board ────────────────┐          ┌──────────────────── MacBook Pro (brain) ────────────────────┐
 │  mic ─► Opus/PCM encode ─────────── Wi-Fi ─────┼─────────►│  Silero VAD ─► Smart Turn ─► ASR (Parakeet/Whisper, MLX)    │
 │                                                │ websocket│                                   │                         │
 │  speaker ◄─ decode ◄────────────────────────── ┼──────────┤  Kokoro TTS ◄── LLM (Ollama local / cloud for hard asks)    │
 │  AMOLED face ◄─ emotion tag ◄───────────────── ┼──────────┤        (streams text sentence by sentence + emotion tag)    │
 │  touch / IMU (pet, shake, pick up)  ───────────┼─────────►│  state: mood, memory, tools (MCP)                           │
 └────────────────────────────────────────────────┘          └─────────────────────────────────────────────────────────────┘
```

**Why split it like this?** The ESP32-S3 has 8MB of RAM. It can capture and play audio and draw a face, but it can't run a speech model or an LLM. The Mac can. So the board is a thin client, the same way a smart speaker works.

### Hardware

| Part | Details |
|---|---|
| Board | Waveshare ESP32-S3-Touch-AMOLED-1.8: ESP32-S3R8, 8MB PSRAM, 16MB flash, Wi-Fi + BLE 5 |
| Display | 1.8" 368x448 AMOLED, QSPI. SH8601 + FT3168 touch on V1; CO5300 + CST820 on V2. **Check the label on the back.** |
| Audio | ES8311 codec, onboard mic and speaker |
| Sensors | QMI8658 IMU (motion), PCF85063 RTC (clock) |
| Power | AXP2101 PMU, 3.7V 1000mAh LiPo with PCM on MX1.25 (check polarity). USB power for development. |
| Server | MacBook Pro M6, 16GB unified memory, 12 CPU / 12 GPU cores |

### Memory budget on the Mac (16GB)

| Component | Rough size |
|---|---|
| Silero VAD + Smart Turn | < 0.5 GB |
| ASR (Parakeet 0.6B or Whisper large-v3-turbo, MLX) | 1 to 2 GB |
| LLM (Gemma 4 12B Q4, or a 4 to 8B tool-calling model) | 3 to 8 GB |
| Kokoro TTS (82M) | < 1 GB |
| macOS + VS Code + browser | 4 to 6 GB |

If things feel tight, drop to a smaller LLM first. That's the biggest lever.

### Latency target

**1 to 1.5 s** from when you stop talking to when Alere starts talking. A rough budget:

| Stage | Budget |
|---|---|
| End-of-turn decision (VAD silence + Smart Turn) | 200 to 400 ms |
| ASR on the final chunk | 100 to 300 ms |
| LLM time to first sentence | 300 to 500 ms |
| TTS first audio chunk | 100 to 200 ms |
| Wi-Fi + buffering | 50 to 100 ms |

The trick is **streaming**: don't wait for the whole LLM reply. As soon as the first sentence is ready, send it to TTS; as soon as TTS has the first audio chunk, send it to the board.

---

## 2. Tooling setup (do this first)

1. **Homebrew** (macOS package manager).
2. `brew install python@3.12 uv git ffmpeg portaudio`
   - Don't use the system Python (3.9.6). `uv` manages Python versions and virtual environments for us.
3. **Ollama** (`brew install ollama` or the app), then `ollama pull` a model to test.
4. **VS Code** with the **ESP-IDF** extension (installs the ESP-IDF toolchain) and the **Claude Code** extension.
5. A git repo in `~/Alere`, with folders `server/`, `firmware/`, `docs/`.

Check: `uv --version`, `ollama list`, and the ESP-IDF "hello_world" example flashing to the board.

---

## 3. Phases

### Phase 0: Board bring-up (short)

Plug the board in over USB, flash Waveshare's demo or ESP-IDF `hello_world`, and confirm the screen, touch, mic and speaker work. Note whether it's a V1 or V2 board.

**You'll learn:** ESP-IDF build/flash/monitor cycle, serial logs, partition tables, what PSRAM is for.

---

### Phase 1: Mac-only voice loop

Everything on the Mac, using the laptop mic and speakers. Push-to-talk is fine here.

```
laptop mic ─► record until Enter ─► ASR ─► LLM ─► TTS ─► laptop speakers
```

- `server/` as a `uv` project.
- ASR: `parakeet-mlx` or `mlx-whisper` (Whisper large-v3-turbo).
- LLM: Ollama HTTP API with a short persona system prompt. Try Gemma 4 12B, compare with a smaller model.
- TTS: Kokoro (82M), pick a voice.
- Log time per stage.

**Done when:** you can hold a back-and-forth spoken conversation on the Mac, and you have a printed latency breakdown.

**You'll learn:**
- How ASR models work (encoder/decoder, why Whisper hallucinates on silence).
- Local LLM inference: Ollama, quantization (Q4/Q8, GGUF), MLX vs llama.cpp, tokens per second vs time to first token.
- TTS basics: voices, sample rates, why sentence-level chunking matters.
- Persona prompting: how a system prompt shapes tone and length (voice replies must be short).

---

### Phase 2: Hands-free turn-taking + streaming

Remove the push-to-talk. Make it feel like a conversation.

- **Silero VAD** decides "is someone speaking right now?" on 30ms frames.
- **Smart Turn** (v3.x) looks at the audio after a pause and decides "are they actually done, or just thinking?" This is what stops the bot from interrupting you mid-sentence.
- Stream every stage:
  - ASR on the utterance as soon as the turn ends.
  - LLM tokens streamed; split into sentences.
  - Each sentence goes to TTS immediately; audio plays while the next sentence is generated.
- **Barge-in:** if you start talking while Alere is speaking, stop playback and listen.
- Add an **emotion tag** to LLM output, e.g. `[happy]`, so later phases can drive the face.

**Done when:** you can talk naturally without pressing anything, it rarely cuts you off, you can interrupt it, and first audio is around 1 to 1.5 s.

**You'll learn:** voice activity detection, end-of-turn detection (acoustic vs semantic), asyncio pipelines and queues, streaming latency measurement, echo and barge-in problems, how prosody changes when TTS gets sentence fragments vs full sentences.

---

### Phase 3: Board firmware + Wi-Fi audio link

Move the ears and mouth onto the board.

- **Option A (recommended start):** use the **xiaozhi-esp32** firmware, which already supports many ESP32-S3 boards with displays, handles mic/speaker, Opus audio and a websocket protocol. Write a Python server on the Mac that speaks its protocol and plugs into the Phase 2 pipeline.
- **Option B (more learning):** write your own ESP-IDF firmware: I2S audio via ES8311, Opus or raw 16kHz PCM, websocket client, simple JSON control messages.
- Either way: board connects to Mac over local Wi-Fi via websocket. Mac does VAD on incoming audio.
- Messages: audio frames up; audio frames + `{"type":"emotion","value":"happy"}` + text down.

**Done when:** you talk to the board, the Mac thinks, the board speaks back, all over Wi-Fi.

**You'll learn:** embedded C/C++ and ESP-IDF components, FreeRTOS tasks, I2S audio, audio codecs (Opus, sample rates, frame sizes), websockets, jitter buffers, designing a small binary/JSON protocol, how network latency adds up.

---

### Phase 4: Face, emotions, and the "pet"

Make it feel alive.

- **LVGL** on the AMOLED: animated eyes/face with states like idle, listening, thinking, speaking, happy, sad, sleepy.
- Map LLM emotion tags to face animations.
- Touch: tap to wake, stroke to "pet".
- IMU: shake to annoy it, face-down to make it sleep.
- RTC: time-of-day mood (sleepy at night).
- Simple **pet state** on the server: mood, energy, affection, decays over time and changes with interactions. Feed it into the system prompt so the personality reacts.
- Battery: run on the LiPo, read charge from the AXP2101, show a battery icon, light sleep when idle.

**Done when:** it sits on your desk with an idle face, wakes when touched or spoken to, and its face matches what it says.

**You'll learn:** LVGL, display drivers and frame buffers in PSRAM, sensor reading over I2C, state machines, power management on battery devices, game-design style "needs" systems.

---

### Phase 5: Tools, agent loop, and model routing

Let Alere do things, and get smarter when it needs to.

- **Tool calling:** give the LLM tools (time, weather, timers, notes, calendar). Expose them via **MCP** so the same tools work with any model.
- **Narration while working:** while a tool runs, Alere says something short ("Let me check...") so silence doesn't feel broken.
- **Routing:** a cheap first step decides whether a question needs the local model or a cloud model (Claude or DeepSeek). Hard reasoning, long answers or fresh facts go to the cloud. Keep a fast local path for chit-chat.
- Keep API keys in `.env`.

**Done when:** "set a timer for 10 minutes" works, "what's the weather" works, and a hard question visibly gets routed to the cloud with a short spoken filler while it waits.

**You'll learn:** function/tool calling formats, MCP servers and clients, agent loops (call, observe, respond), routing and classification, cost vs latency vs quality trade-offs, cloud API usage.

---

### Phase 6: Memory, RAG, and persona

Make it remember you.

- **Short-term memory:** rolling conversation history with summarization when it gets long.
- **Long-term memory:** after each conversation, extract facts ("Glen likes coffee") into a small store (SQLite + embeddings, e.g. `sqlite-vec` or LanceDB). Retrieve relevant ones into the prompt (RAG).
- **Persona:** a written character sheet (name, personality, quirks, speaking style) plus the pet state. Tune until it sounds like one consistent character.

**Done when:** it remembers something you told it yesterday and brings it up naturally.

**You'll learn:** embeddings and vector search, RAG design, context window management, memory extraction prompts, persona and character consistency.

---

## 4. Later ideas

- **Fast talker / slow thinker:** a small model replies instantly while a big model thinks in the background and follows up.
- **On-device wake word** (e.g. ESP-SR / WakeNet) so the board only streams after "Hey Alere", saving battery and privacy.
- **Tailscale** so Alere works away from home Wi-Fi, still talking to the Mac.
- **Cloud speech-to-speech** experiment (a realtime voice API) to compare latency and feel against the local chain.
- 3D-printed case.

---

## 5. Learning map

| Topic | Phase |
|---|---|
| Local LLM inference, quantization, MLX, Ollama | 1 |
| ASR | 1 |
| TTS and prosody | 1, 2 |
| Persona prompting | 1, 6 |
| VAD | 2 |
| Turn detection | 2 |
| Streaming latency | 2, 3 |
| Edge AI / embedded | 0, 3, 4 |
| Tool calling, MCP, agent loops | 5 |
| Model routing | 5 |
| Memory, RAG | 6 |

## 6. Risks and open questions

- **V1 vs V2 board:** display and touch drivers differ. Check before writing display code.
- **xiaozhi-esp32 support:** confirm this exact board (and V1/V2) is supported, or what porting is needed.
- **16GB RAM:** a 12B model plus everything else is tight. Measure, then pick the LLM size.
- **Echo:** the board's speaker is next to its mic, so Alere may hear itself. Mute the mic while speaking at first; proper echo cancellation later.
- **Wi-Fi jitter:** may need a small jitter buffer on the board.
